# Verification

One command checks everything in this repository that can be checked without building the device:

```bash
python -m pytest
```

It checks the vendored design basis, the interfaces between the units, the rules of the parts lists, the layout by unit and the text files. Once drawings, boards and firmware exist again, it also regenerates and renders the models, reads their drawings and STEP files, places the assemblies, runs KiCad's rule checks, reads the fabrication sets, runs the circuit testbenches, builds the firmware and lints the parts lists. The cases run one area at a time from the command line as well (`python -m hwcheck spec`), and all of it runs in [CI](#ci).

> [!IMPORTANT]
> **A green gate does not mean the design works.** It means the files are consistent with themselves, with what they declare and with the design basis. Nothing in this repository has been built or measured.
>
> **The designs of the device arrive unit by unit; the base unit and the maser's detection chain have their drawings, wiring pages and parts lists.** The designs of the retired concept were removed on 2026-12-29, because they described a device that the design basis no longer builds. Each folder names the package that owns it ([Layout and owners](#layout-and-owners)). An area of the gate with nothing to check says so. Beside the designs there are small made-up examples of every route under `tests/fixtures/`, on which the gate tests itself and which a design package can copy.

## Set up

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv venv .venv
uv pip install -e ".[dev]"
```

Then run everything with the environment's interpreter: `.venv/bin/python` on Linux and macOS, `.venv\Scripts\python.exe` on Windows. The install makes three packages importable: `hwcheck` (the gate, `tools/hwcheck`), `cadlib` (`cad/_lib`) and `pcblib` (`pcb/_lib`), the two libraries that the design generators share. After a change of `pyproject.toml`, install again.

`dev` brings the solid-modelling kernel, [build123d](https://build123d.readthedocs.io/) (about 0.5 GB), with which machined parts are modelled. It is also the optional group `cad`; an environment without it reports the generators and cases that need it as blocked.

Four external programs do the work that Python cannot. Each is found through an environment variable first, then on `PATH`. Nothing else is searched, with one exception: the circuit simulator is also looked for beside `kicad-cli`, where KiCad installs it as a shared library.

| Program | Used for | Environment variable | Names tried on `PATH` |
|---|---|---|---|
| [OpenSCAD](https://openscad.org/) | Rendering `.scad` models to STL | `OPENSCAD` | `openscad`, `openscad-nightly` |
| [KiCad](https://www.kicad.org/) command line | ERC on schematics, DRC on boards | `KICAD_CLI` | `kicad-cli`, `kicad-cli-nightly` |
| [PlatformIO](https://platformio.org/) Core | Building and testing firmware | `PIO` | `pio`, `platformio` |
| [ngspice](https://ngspice.sourceforge.io/) | Running the circuit testbenches | `NGSPICE` (the program, or its shared library) | the library beside `kicad-cli` (`ngspice.dll`, `libngspice.so`), then `ngspice`, then the library the system knows |

**A check whose program is missing is blocked: a SKIP with the reason, not a pass.** The same holds for the kernel. Add `--require-tools` (or set `HWCHECK_REQUIRE_TOOLS=1`) to turn every such skip into a failure. CI does.

Host unit tests of a firmware project need two more programs, `gcc` and `g++`, on `PATH`: see [A firmware project](#a-firmware-project).

The gate was developed with OpenSCAD 2021.01, KiCad 10.0.9 (whose library is ngspice 47), PlatformIO Core 6.2.0 and build123d 0.15.0 on Python 3.13. The mesh checks were also compared with an OpenSCAD nightly (2026.12.27) on both of its backends, CGAL and Manifold: bodies, voids, volumes and sizes were the same on all three.

Other settings, all optional:

| Variable | Effect |
|---|---|
| `OPENSCAD_ARGS` | Extra arguments for OpenSCAD, for example `--backend=Manifold` on a nightly build |
| `HWCHECK_JOBS` | Parallel jobs: for a firmware build, for rendering the models and for running the generators of `regen`. Default: the number of cores, at most 4 |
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
| Run every generator again and export every fabrication set | `python -m hwcheck regen --all` |
| See what that would change, and write nothing | `python -m hwcheck regen --all --check` |
| Regenerate one folder | `python -m hwcheck regen cad/head` |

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
| skipped | Blocked: the program or the kernel the check needs is not installed. The summary line says which |
| failed | Everything else: a failure, a missing program under `--require-tools`, or a known defect that fails differently or passes |

The checks write nothing into the repository: generators, renders, KiCad and firmware builds all work in a scratch folder that is removed afterwards. Only `python -m hwcheck regen` and `python -m hwcheck bom --write-summary` write, and they say what. Outside the repository the programs keep what they always keep in the user's own folders: PlatformIO its packages and caches, KiCad its settings.

Most tests in `tests/harness/` use stand-ins for the three programs and run anywhere. A few run the real OpenSCAD and kicad-cli on tiny fixtures; they are skipped, or fail under `--require-tools`, when the program is missing.

## Layout and owners

The design basis has three units, and the repository is laid out by unit. Every folder below holds a `README.md` that names its owner package, the requirements it will meet and when its content is finished. Only the owner package writes in a folder; where a folder is shared, its page names the owner of each file.

| Unit | Drawings | Boards | Firmware and software | Parts lists |
|---|---|---|---|---|
| Head | `cad/head`, `cad/head-magnet` | `pcb/head-frontend`, `pcb/tank-card`, `pcb/gradient-board`, `pcb/e-screen` | – | `bom/head` |
| Base unit | `cad/base-unit` | `pcb/base-safety`, `pcb/base-gain`, `pcb/gradient-amp` | `software/console` | `bom/base-unit` |
| Maser research module | `cad/maser-magnet`, `cad/maser-resonator`, `cad/maser-optics`, `cad/maser-enclosure` | `pcb/maser-driver`, `pcb/maser-interlock` | `firmware/maser-controller` | `bom/maser-module` |
| All units | `cad/test-fixtures`, `cad/assemblies`, `cad/_lib` | `pcb/_lib` | – | `bom/test-equipment` |

Beside these: `docs/wiring` (the interfaces and the wiring pages), `docs/sourcing` (requests for quotation and sourcing notes), `assembly` (guides), `verification` (bench procedures and the gate before human contact) and `spec/change-requests`.

A package that adds a folder under `cad/`, `pcb/`, `firmware/` or `software/` gives it a `README.md` that names its owner in the same form; a design rule fails a design folder without one. The packages are those of the rebuild plan in force; the gate holds their list (`hwcheck.spec.PACKAGES`).

The work has to end in something a builder can order or make. So a folder is not finished by a file that passes: **a made part is finished with its dimensioned drawing, a machined part with its STEP file as well, a board with its layout and its fabrication set, a bought part with a line that says how it was sourced, and a bought module with a wiring page.** The pages of the folders say what each kind needs; the gate checks the part of it that it can ([A model](#a-model), [A board](#a-board)).

## What each check proves

### cad

| Case | Proves | Does not prove |
|---|---|---|
| `<generator>::content` | Run now, the generator writes the same content as the committed files. Every file it writes that is committed beside it is compared, and a `.scad` or `.csv` file it writes must be committed. Nobody edited an output by hand or forgot to regenerate | That the numbers in the generator are right |
| `<generator>::byte-identical` | The files come out byte for byte the same on Windows and on Linux or macOS: LF line endings, written with an explicit `newline` and `encoding`. The check notes how the generator opens its files, so it gives the same verdict on either system | – |
| `<generator>::spec-source` | The generator imports `hwcheck.spec`, so it is wired to the design basis | That every number comes from there. A generator can import the loader and still type numbers in |
| `cad::generated-files` | Every `.scad` and `.csv` file under `cad/` is written by one of the generators in this run, or is declared hand-written with a reason. A drawing that a changed or removed generator left behind is caught | That a hand-written file is right. Nothing regenerates it |
| `<model>::expectations` | A valid expectation file lies beside the model. It names the process and the general tolerance; the tolerance, the declared smallest wall and feature and every wall line are within the [rules of that process](#process-rules) | That a shop will make the part: the rules are lower bounds for a first check, not a quotation. And **that the declared smallest wall and feature are those of the drawing**: they are what the designer states, and nothing measures them |
| `<model>::render` | OpenSCAD renders the model within the time limit, with no warning | – |
| `<model>::watertight` | The surface is closed and consistently oriented | – |
| `<model>::bodies` | The model is the declared number of separate solids. Two parts that are meant to be one but do not touch are caught | That one body is strong enough where it joins |
| `<model>::enclosed_voids` | No cavity is sealed inside the solid, so every pocket and channel can be reached | That the opening is large enough for what must go in. Declare a clear path for that |
| `<model>::bounding_box_mm`, `::volume_cm3`, `::mass_g` | Size, volume and mass (volume times the declared density) are as declared | The mass of anything that is not drawn: magnets, windings, fasteners |
| `<model>::fits_within_mm` | The part is no larger than the space it is declared to go into | That it fits in the assembly. Only the three overall dimensions are compared |
| `<model>::clear_path:<id>` | A straight line (or a bundle of nine lines around it, with `radius_mm`) from one point to another meets no material. Use it for an insertion path, a bore or a beam | Clearance for a shape other than a round bundle, or along a curved path |
| `<model>::wall:<id>` | Along a straight probe line, every wall that the line passes through has at least the declared thickness, which is never below the smallest wall of the process. Two thin walls on one line do not add up to a thick one | Wall thickness anywhere else. A thin wall that no line crosses is not found |
| `<model>::outputs` | Only for a model that declares outputs, or whose process needs one to be finished: the drawing or exchange file lies beside the model, is not empty and begins as a file of its kind does (a STEP file with `ISO-10303-21;`, a PDF with `%PDF-`, an SVG with an `<svg` element, a DXF with a `SECTION`, an STL with `solid` or a triangle count that fits its size) | What the file shows: only its first bytes are read. That is the business of `::drawing` and `::step` |
| `<model>::drawing` | Every made part (every process but `bought`): `<model>.drawing.svg` lies beside the model and a generator of the folder writes exactly that file in this run. Its title block names part, material, process and general tolerance of the expectation file and the identifier of the vendored design basis. Every dimension under `critical` is drawn with the same nominal size, tolerance, datum and inspection method and stands in the inspection table, and every text that the drawing shows for them is, cell by cell, what its data say. A part cut from sheet or by wire also has `<model>.dxf`, written by the same generator | **That the drawing is complete**: a feature without a size or a place is not found, the review looks for it. That a view shows the shape of the model, and that a nominal size is the size of the solid: the numbers of a drawing come from the parameters of its generator and are compared with the expectation file, not with the mesh |
| `<model>::step` | Every machined part (`cnc-metal`, `cnc-plastic`, `turned`, `wire-edm`, `sheet-metal`) and every model that declares the output `step`: the STEP file is there, the kernel reads exactly one solid from it, and that solid is the model as generated now: its volume is that of the mesh within 0.1 %, its size and its centre of mass are those of the mesh, and every face and every edge of it (kind, area or length, centre) is one of the STEP file that the generator writes in this run, and the other way round. A hole that moved is found, in a symmetric part too | That a shop can machine it. For a `bought` model that declares a STEP file nothing writes that file again, so only volume, size and centre of mass are compared |
| `<assembly>::interference` | The parts of `cad/assemblies/<name>/assembly.yaml`, placed as declared, share no volume, pair by pair (every pair unless the file lists pairs). Two parts may touch | Anything about a part that is not placed or a pair that is not declared. A curved face is a faceted one: two round parts drawn line to line can share a sliver |
| `<assembly>::clearance:<id>` | The smallest distance between two placed parts is at least the declared value | Clearance for a part in motion, or under tolerance: the parts are at their nominal size |
| `<stack file>::stack:<id>` | Every layer of a declared stack is thicker than 0, and the layers add up to the declared total within its tolerance. A thickness is read from the design basis by its key, or is a number with its source | That a number is right at its source, and that the stack was drawn as it is declared |

The gate runs every generator, here and under pcb, in Python's UTF-8 mode (`PYTHONUTF8=1`), whatever the shell that started it has set. What a generator reads and writes as text is then the same on every system, so `::content` gives the same verdict everywhere. A generator that names no `encoding` still fails `::byte-identical`: run by hand on a Windows machine it would write that machine's code page.

The mesh checks look at the rendered solid alone. They cannot see whether a part fits its neighbours or carries its loads.

The models are rendered once per run, up to four at a time, the first time a case needs a render; with `-k` only the models asked for are rendered.

**The smallest wall is declared, not measured.** `min_wall_mm` and `min_feature_mm` are held to the rule of the process, and the render is measured only along the wall lines that the file draws. A part whose file declares 2 mm and draws no line through a wall of 0.5 mm passes every case. So draw a wall line through the thinnest wall of every part, with `min_mm` equal to `min_wall_mm`; the review of a part looks for that line. A measurement of the thickness of the whole solid is not part of the gate yet.

### pcb

| Case | Proves | Does not prove |
|---|---|---|
| `<generator>::content` | Every `pcb/**/generate_*.py`: run now, it writes the same content as the committed files beside it. A schematic, a board or a library file that it writes must be committed | That the circuit is right |
| `<generator>::spec-source` | As for cad | As for cad |
| `<generator>::netlist`, `::footprints` | Only for a `generate_schematic.py`, which writes a netlist: it has components and at least one net that joins two pins, and every component names a footprint | That the circuit and the footprints are right |
| `<schematic>::erc` | KiCad's electrical rules check reports no error. All violations are returned as data | Anything KiCad's rules do not cover |
| `<board>::drc` | KiCad's design rules check reports no error, including the comparison with the schematic when one lies beside the board. Zones are filled before the check | Manufacturability beyond the limits that the project file states: for a board written by `pcblib` the smallest track, gap, ring, hole and distance to the edge that a named board house makes |
| `<schematic>::library`, `<board>::library` | Every symbol and footprint comes from a library that the project's own table names and that lies in the repository (`${KIPRJMOD}/...`): 0 references to a library of the machine | That the symbol or the land pattern suits the part: read the data sheet |
| `<board>::fab` | The fabrication set in `fab/` beside the board is complete and was exported from the board as it is now: a Gerber file for every copper layer, both solder masks and the outline, a drill file, a position file and a parts list; no file missing or changed after the export; the outline closed; every footprint with a line in the parts list; board file, schematic and project file unchanged since the export. The case reads files and needs no program | That a manufacturer accepts the set, and that the parts can be bought |
| `<schematic>::sim` | Only for a testbench that a `hwcheck.yaml` declares: its simulator netlist, exported by `kicad-cli`, runs in ngspice, and every measured value lies within its limits, each of which is tied to the design basis. Every part that stands in the testbench and on the board it names, under the same reference, has the same value and part number in both | **That the testbench joins its parts as the board does**: only values and part numbers are compared, so write both circuits with one function. That the device cards are those of the real parts, and anything the testbench does not measure. The copper of the board, its stray capacitance and resistance, is not in the circuit |
| `pcb::models` | Every device card under `pcb/_lib/models` states its source, its kind of evidence and the day it was read | That the card is right |
| `pcb::sim-declarations` | Every `sim` section under `pcb/` can be read | – |

A violation that the designer **excluded in KiCad** does not fail either case, as it does not in KiCad itself. It is not counted as an error or a warning. The summary line counts the exclusions apart, `python -m hwcheck pcb -v` lists each one with the reason typed in KiCad (or says that none was given), and the returned data marks it with `excluded` and `comment`. So the gate does not prove that an exclusion is justified: read the reasons. A board that should have none sets `fail_on: [error, exclusion]`.

Netlists are not compared byte for byte: a netlist writer may put a date and random tags into them.

The exports of a fabrication set hold no date and no program version, so the same board gives the same files again. A new version of KiCad may still write a file differently; `python -m hwcheck regen --all` then reports those files as changed, and that is the moment to look at them and commit them.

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
| `bom::rules` | The rules file is there and well formed, with no key twice. Every prohibition in it still stands, as whole words, in its requirement in the design basis, and the volume limit is the number that requirement states, in its unit. No total over the units lies in `bom/` | That the word patterns of the rules catch every forbidden part: see below |
| `<parts list>::lint` | The header is the one of the rules and the file lies in the folder of a unit. Every line has a part name, a positive quantity, a price that is a number, a currency, the date of the price (not later than today) and a status from the closed list. Every bought line also has a manufacturer part number and a vendor, so it is **orderable**; its price is above zero unless the line is `unverified`. A line with the status `verified-page` gives the address of that page and the lead time it showed in its notes; a line with the status `quotation` names its request for quotation, a file under `docs/sourcing/` that exists and states specification, quantity, acceptance test and delivery. No line names a part that the design basis keeps out of its unit | That a part number exists, is in stock or is the right part, or that the page shows the price and the lead time. Nothing is looked up |
| `bom/<unit>::summary` | `bom/<unit>/SUMMARY.md` holds what the files give today: at its head the count of the `unverified` lines and every one of them by name, then lines, totals per currency, lines per status and the dates of the oldest and the newest price | That the prices are current: a price of any age passes, and the summary only dates it. A total is as good as the statuses of its lines |
| `<model>::bom` | The parts-list lines that the model's expectation file names exist, buy enough, and contain the words given for them (a material, say) | That the line describes the part correctly in every other respect |
| `<generator>::bom` | Every component of the board's netlist maps to a parts-list line that buys enough of it, and every line is placed on the board or declared off it | That the mapped part suits the circuit |

The rules look for forbidden parts by **words** in the part name, the manufacturer, the part number and the notes. A laser that is called a laser is found, under any of the names that the pattern of its rule lists; a design rule holds one example to every such name. A connector with a steel shell and a neutral name is not found, and neither is a cable type with a steel centre conductor that the rule does not name: reading the data sheet stays the designer's work, and the bench test of the head (T-V7 of the design basis) is what finally shows it. The words of the notes count too, so a note that names a forbidden thing ("replaces the steel screw") is found and is to be worded without it.

A repository without `bom/RULES.yaml` gets the base lint of seven columns and one `bom::totals` case instead. This one must have the file, and says so in `pyproject.toml` (`[tool.hwcheck] required_files`): the case `bom::rules` then exists without the file and fails, and no parts list passes its lint. The same holds for `docs/wiring/interfaces.yaml` and `spec::interfaces`.

### spec

| Case | Proves | Does not prove |
|---|---|---|
| `spec::vendored-copy` | `spec/design_basis.yaml` has the SHA-256 recorded in `spec/SOURCE.json`: it is the copy that was vendored, unedited | That it is the twin's current version. Compare the recorded commit with the twin |
| `spec::loads` | The copy is a YAML mapping that `hwcheck.spec.load()` returns | That its numbers are right |
| `spec::design-basis` | The copy is a design basis, not the stand-in that marks itself `placeholder: true` | That it is complete |
| `spec::interfaces` | `docs/wiring/interfaces.yaml` is there and holds the twelve interfaces of the design basis, each in its form, with no key and no identifier twice. Every number in it is tied to a key of the basis or to the words of a requirement, and agrees **in value and in unit**; no digit and none of the number words zero to twelve stands in free text | That the file is complete: a number of the basis that the file leaves out is not missed (a design rule pins the entries that are there). That a number spelt in other words (a pair, a single, both) is right. That the choice of a connector or a conductor is a good one: the design basis names no connector |
| `spec::change-requests` | Every file under `spec/change-requests/` is a change request in the format of [that folder's page](../spec/change-requests/README.md): its name, its keys, a package of the plan, kind and status, evidence, and requirements that the design basis has | That the request is right. The orchestrator decides it |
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
| `test_layout.py` | No file lies under the twelve removed design folders. The known-defect list is empty. `bom/RULES.yaml` and `docs/wiring/interfaces.yaml` exist and are declared required, and the gate fails on a copy of the repository that lost one. Each of the 28 folders of the layout has a page that names its owner package, which is a package of the rebuild plan in force, and requirements that the design basis has; so does every other folder under `cad/`, `pcb/`, `firmware/` and `software/`. No text names a package key that the plan no longer has | the rebuild plan |
| `test_retired_designs.py` | No signal-chain board, no PCB coil board and no Hall controller exists. No design file under `cad/`, `pcb/`, `firmware/` or `software/` uses a Hall sensor, and none in the imaging path converts frequency. Every item that REQ-SYS-004 keeps out of the head has exactly one rule in `bom/RULES.yaml`, every alternative of every rule's pattern has an example that it finds, and no parts list holds a forbidden part | REQ-ELE-004, REQ-SHM-007, REQ-ELE-001, REQ-SYS-004 |
| `test_superseded_numbers.py` | No text file names one of four numbers of the retired concept outside a paragraph marked as history: in the spelling of prose, or in that of a design file (in SI units, with an exponent, or as the value of a name that says it is a field in tesla) | the design basis, section "What changed" |
| `test_banners.py` | The pages that still describe the retired concept carry a dated note at their head: research design, not a medical device, the maser is not in the head and gives no imaging benefit, the numbers are superseded | the system memo of the design basis |
| `test_interfaces_file.py` | The tether, the tank rating, the gradient limit and the shim and lock channels of the interface file are those of the design basis, read from it. Changing the value of any one number of the file is found, and so is writing it in any other unit. The conductors and limits of every interface are pinned by name, so that a deleted limit shows. The retention of the cubes carries the factor of its requirement | REQ-SYS-005, REQ-SYS-009, REQ-PLT-011 |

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
- Commit the outputs. After any change, regenerate (`python -m hwcheck regen cad/<part>`) and commit them together.
- Write the drawing of the part from the same numbers, with `cadlib.drawing` ([A drawing](#a-drawing)). A machined part is built with the solid kernel and exported with `cadlib.brep` ([A machined part](#a-machined-part)); a printed or cast part is written as OpenSCAD text.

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
render_timeout_s: 300           # optional (default 300): the time limit of the render of this model
critical:                       # required for a made part: the dimensions its drawing shows with a tolerance
  - id: bore                    # lower-case letters, digits, hyphens
    what: bore for the cable gland
    nominal_mm: 12.0
    tolerance_mm: [0.0, 0.6]    # [lower, upper] deviations; or one number for plus and minus
    datum: A                    # the face or axis it is measured from, as the drawing marks it
    method: pin gauge           # how it is inspected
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
  walls:                        # optional; draw one through the thinnest wall of the part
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

`critical` is what the drawing of the part must show ([A drawing](#a-drawing)). A tolerance band narrower than the process holds fails `::expectations`, like a general tolerance that is too tight.

A model that is not bought or made says why instead: `bom: {waived: "<reason>"}`. A model with no `bom` entry fails its `::bom` case.

Put the end points of a path or a wall line clear of any surface. A point exactly on a face has no defined side.

State what the part **must** be, not what the render happens to give. If a drawing has two bodies where one part is meant, the expectation is `bodies: 1` and the case fails until the drawing is fixed.

`tolerance_mm` is the manufacturing tolerance. `render_tolerance_mm` is something else: how closely the rendered solid must match `bounding_box_mm` and `fits_within_mm`. It stays tight whatever the process, so that a loose manufacturing tolerance cannot hide a drawing that is the wrong size. (Before 2026-12-29 the key `tolerance_mm` had this second meaning and was optional.)

#### Process rules

`process` is one of ten. For each, [tools/hwcheck/rules.py](../tools/hwcheck/rules.py) gives the smallest wall, the smallest feature and the tightest general tolerance that may be asked, each with its source: a page that was read on 2026-12-29, or an engineering estimate marked as such. The table repeats the values for the reader, in millimetres, and names the kind of source; a test holds it to the file, where the sources are.

| `process` | Meaning | Smallest wall | Smallest feature | Tightest tolerance | Source of its limits | Needs to be finished |
|---|---|---:|---:|---:|---|---|
| `fdm` | fused filament printing | 0.8 | 0.8 | 0.5 | a design guide (wall, tolerance); an estimate (feature) | – |
| `sls` | laser-sintered polyamide | 0.8 | 0.8 | 0.3 | a design guide | – |
| `cnc-plastic` | milled plastic or laminate | 1.0 | 1.0 | 0.02 | a design guide | `drawing` or `step` |
| `cnc-metal` | milled metal | 0.5 | 1.0 | 0.02 | a design guide | `drawing` or `step` |
| `turned` | turned on a lathe | 0.5 | 0.5 | 0.02 | two design guides | `drawing` or `step` |
| `wire-edm` | cut by wire erosion | 0.25 | 0.3 | 0.01 | estimates; no page with numbers could be opened | `drawing` or `step` |
| `laser-cut` | cut from sheet by laser | 1.0 | 0.6 | 0.13 | a design guide (feature, tolerance); an estimate (web) | `dxf` or `drawing` |
| `sheet-metal` | cut and bent sheet metal | 0.6 | 1.0 | 0.25 | a design guide | `dxf` or `drawing` |
| `cast` | cast resin in a mould | 1.0 | 0.5 | 0.1 | estimates, to be confirmed by a trial casting | – |
| `bought` | bought as it is | – | – | – | no rule: `tolerance_mm` is the tolerance of the part as sold | – |

Four of the values are rounded down from their source by a hundredth or two of a millimetre (0.5 for 0.51 mm, 0.6 for 0.61 mm twice, 1.0 for 1.02 mm): the rule is a first check and the shop has the last word.

A value below the rule fails `::expectations`, and the message names the source. The rules are lower bounds for a first check. They are not design numbers of the device, so they do not come from the design basis, and they were not measured on a part of this project. If a shop quotes a tighter value in writing, change the rule in `rules.py` with that source; do not work around it in one expectation file.

#### Outputs

`outputs` lists the files that must lie beside the model, named after it:

| Output | File beside `<model>.scad` | For |
|---|---|---|
| `drawing` | `<model>.drawing.pdf` or `<model>.drawing.svg` | a dimensioned drawing: views, dimensions, tolerances |
| `step` | `<model>.step` or `<model>.stp` | a solid model that a machining program reads |
| `dxf` | `<model>.dxf` | a flat outline for cutting |
| `stl` | `<model>.stl` | a committed mesh, where a print service wants a file |

A machined, turned or wire-cut part needs `drawing` or `step`, and a laser-cut or bent part needs `dxf` or `drawing`: without it the part cannot be ordered, and `::outputs` fails with "not finished". The case reads the beginning of each file, so a stand-in or a file under the wrong name fails. What the files show is checked by the two cases that follow.

### A drawing

**Every made part has a dimensioned drawing, `<model>.drawing.svg`, and the drawing is the controlling document of the part.** Its generator writes it with `cadlib.drawing`, from the numbers that shape the model:

```python
from cadlib import drawing
from hwcheck import spec

basis = spec.load()
sheet = drawing.Sheet(part="block", title="Printed block with a slot", material="PLA",
                      process="fdm", tolerance_mm=0.5, basis_id=basis["basis_id"], scale=2.0)
front = sheet.view("front", at=(40.0, 110.0))           # where the origin of the part lies on the sheet
front.polyline(outline, closed=True)                     # points in the coordinates of the part, mm
front.datum("A", (0.0, height / 2.0))
front.dimension("length", (0.0, 0.0), (length, 0.0), nominal_mm=length, tolerance_mm=0.5,
                datum="A", method="caliper", what="length over the two end faces", offset_mm=-12.0)
front.size((length, 0.0), (length, height), nominal_mm=height, offset_mm=-12.0)   # the general tolerance holds
front.size((0.0, height), (slot_from, height), nominal_mm=slot_from)              # where the slot begins
sheet.write(out / "block.drawing.svg")                   # title block and inspection table are added
```

A view takes `rect`, `circle`, `polyline`, `line` (styles `visible`, `hidden`, `centre`), `hatch` for a section, `edges` for projected edges, `datum`, and four kinds of dimension:

| Call | For | Where it stands |
|---|---|---|
| `dimension`, `diameter` | a size with a **tolerance of its own**: it needs nominal size, tolerance, datum and inspection method | in the view, in the inspection table, and under `critical` in the expectation file; `::drawing` compares the three |
| `size`, `size_diameter` | **every other size and place**: the nominal size alone, for which the general tolerance of the title block holds | in the view only |

**A drawing dimensions the whole shape: the overall sizes, and for every hole, slot and step its size and its place.** The part must be makeable from the drawing alone, because the drawing is the controlling document. The gate cannot check that: it does not know the features of the part, so a missing width is not found. Whoever draws a part and whoever reviews it goes through its features one by one.

The distance of the two points of a dimension (or twice the radius) must be the nominal size that it states; otherwise the library raises an error. A dimension of a view that is not to scale there says `to_scale=False` and is underlined. `count=4` writes `4x` before a diameter.

Look at the drawing once before you commit it: open the SVG in a browser. The library puts texts beside their lines, and cannot see that two of them collide; `offset_mm`, `angle_deg` and `leader_mm` move them.

The expectation file lists the dimensions with a tolerance of their own under `critical`. The complete example is `tests/fixtures/cad/block/` (and `shim/` for a part cut from sheet, which also writes its outline with `drawing.write_dxf`).

Passing, with `python -m hwcheck cad -v`:

```
PASS   cad/block/block.scad::drawing
       block.drawing.svg: 3 critical dimensions drawn and in the inspection table, 3 plain dimensions; title block PLA, fdm, DB-2026-12-29
```

Failing: a part without a drawing; a drawing that lacks a dimension of the expectation file; a drawing that was not regenerated after a change:

```
FAIL   cad/block/block.scad::drawing
       not finished: no dimensioned drawing block.drawing.svg beside the model. A made part has one, written by its generator from the same parameters
FAIL   cad/block/block.scad::drawing
       block.drawing.svg: critical dimension 'height' has no dimension in the drawing
       block.drawing.svg: critical dimension 'height' has no row of the inspection table in the drawing
FAIL   cad/block/block.scad::drawing
       block.drawing.svg: dimension 'length': its text is '30.00', expected '30.00 ±0.50'
FAIL   cad/block/block.scad::drawing
       block.drawing.svg: differs from what generate_block.py writes now: regenerate it (python -m hwcheck regen --all) and commit it
```

A drawing is regenerated by every run of the gate, so it cannot drift from its generator; and because its title block names the design basis, a new basis makes every committed drawing stale until `python -m hwcheck regen --all` has run.

### A machined part

**A part that is milled, turned, wire-cut or bent is modelled with the solid kernel, not with OpenSCAD**, because a shop reads a STEP file and OpenSCAD cannot write one. Such a part has no `.scad` file. It is found by its expectation file, and its cases are named after its STEP file: `cad/<folder>/<model>.step::bodies`.

```python
import build123d as bd
from cadlib import brep, drawing

centre = bd.Pos(length / 2, width / 2, thickness / 2)
plate = centre * bd.Box(length, width, thickness) - centre * bd.Cylinder(bore / 2, thickness)
brep.export(plate, out, "plate")                         # plate.step and plate.stl
top = sheet.view("top", at=(40.0, 120.0))
top.edges(*brep.view_edges(plate, "top"))               # visible and hidden edges, projected by the kernel
cut = sheet.view("section through the bore", at=(40.0, 190.0))
cut.hatch(brep.section_loops(plate, "XZ", offset_mm=-width / 2))
```

`<model>.step` is committed and goes to the shop. `<model>.stl` is the mesh that the mesh checks read; it is written anew in every run and is not committed. `view_edges` knows the views `front`, `top` and `right`, and returns points in the coordinates of the part, so a dimension is placed at numbers the generator already has. The generator takes `--out-dir`. The complete example is `tests/fixtures/cad/plate/`.

Passing, and failing with a STEP file that an older version of the generator left behind:

```
PASS   cad/plate/plate.step::step
       plate.step: 1 solid, 7 faces, 5.4584 cm3 (-0.001 % against the mesh)
FAIL   cad/plate/plate.step::step
       plate.step: its volume is 5.4038 cm3, the model as generated now has 5.4584 cm3 (-1.00 %, allowed 0.1 %): the STEP file is not the current model
FAIL   cad/holes/holes.step::step
       holes.step: is not the solid that generate_holes.py writes now: a feature has changed since. Regenerate it (python -m hwcheck regen --all) and commit it
           cylinder face of 113.097 mm2 at (-10.000, 0.000, 0.000): only in the committed file
           cylinder face of 113.097 mm2 at (-20.000, 0.000, 0.000): only in the model as generated now
           ...
FAIL   cad/plate/plate.step::step
       not finished: no STEP file plate.step beside the model (a part made by cnc-plastic goes to the shop as a solid). Model the part with the kernel and export it with cadlib.brep.export
```

A STEP file is not compared byte for byte: its header holds a time stamp and the version of the writer, and the last digit of a coordinate may differ between two systems. `::content` therefore leaves STEP files and meshes out. `::step` compares solids, face by face and edge by edge (centres within 0.0001 mm). `regen` keeps a committed STEP file only when its data are the text of the new one with every number within a millionth of a millimetre; any other difference replaces the file.

**Where the kernel runs.** build123d 0.15.0 installs with pip into Python 3.13 on Windows and runs on the development machine: a plate with a bore exports to STEP and reads back as one solid of the volume of its closed form. So the route runs locally, and no export has to go to another machine. Whether the wheels of the kernel install on the CI image is unverified until the first run there. Without the kernel a generator that imports it, the mesh of its part and `::step` are blocked:

```
SKIP   cad/plate/plate.step::step
       build123d not found: install the optional group "cad" into the environment of the gate (uv pip install -e ".[cad]"): the solid-modelling kernel that writes and reads the STEP files of machined parts
```

### An assembly

An assembly is a folder `cad/assemblies/<name>/`. It draws nothing: `assembly.yaml` places parts that are drawn elsewhere, by reference to their models.

```yaml
what: the plate over the block
parts:
  - id: block
    model: cad/block/block.scad
  - id: plate
    model: cad/plate/plate.step
    at: [-5.0, -2.0, 10.5]      # optional: where its origin goes, mm
    turn: [0.0, 0.0, 0.0]       # optional: degrees about x, then y, then z, before it is moved
interference: all               # every pair; or a list of pairs: [[block, plate]]
clearances:
  - id: plate-over-block        # lower-case letters, digits, hyphens
    between: [block, plate]
    min_mm: 0.4
    why: the plate must not rest on the block
```

```
PASS   cad/assemblies/pair/assembly.yaml::interference
       2 parts, 1 pairs, 0 mm3 shared (largest 0.0e+00 mm3)
PASS   cad/assemblies/pair/assembly.yaml::clearance:plate-over-block
       block and plate: 0.500 mm apart, at least 0.4 mm required (the plate must not rest on the block)
FAIL   cad/assemblies/pair/assembly.yaml::interference
       1 of 1 pairs interfere:
           lower and upper share 100.0000 mm3
FAIL   cad/assemblies/pair/assembly.yaml::clearance:gap
       lower and upper are 0.500 mm apart at their nearest, at least 0.6 mm required (the upper block must not rest on the lower)
```

Two parts may touch: a shared face is no shared volume. The volumes and distances are computed on the meshes of the mesh checks; the tests of the harness hold them against closed forms (two overlapping boxes exactly; the lens of two spheres within 0.2 %, the error of their facets).

**A stack** is a sum of thicknesses along one line that must equal a total. It is declared in any file `cad/**/<name>.stack.yaml`:

```yaml
stacks:
  - id: skin-to-wire-centre
    what: from the skin side of the cover to the centre of the coil wire
    total: {basis: coil_wire_centre_to_skin_m}
    tolerance_mm: 0.05
    layers:
      - {id: cover, basis: head_cover_thickness_m}
      - {id: wire-to-its-centre, basis: coil_wire_diameter_m, factor: 0.5}
      - {id: bond, mm: 0.1, source: "bond line, parameter BOND_MM of cad/head/params.py"}
```

A thickness, and the total, is `{basis: <key>}`, read from the design basis (a key in metres; `factor` for a part of it), or `{mm: <number>, source: <where the number comes from>}` for a number of the parameter library of the unit. With both, they must agree. So a stack of the head holds no number of the design basis as a typed value, and follows a new basis by itself.

```
PASS   cad/head/head.stack.yaml::stack:skin-to-wire-centre
       from the skin side of the cover to the centre of the coil wire: 2 layers add up to 1.200 mm, total 1.200 mm (basis coil_wire_centre_to_skin_m), allowed +-0.05 mm
FAIL   cad/head/head.stack.yaml::stack:skin-to-wire-centre
       from the skin side of the cover to the centre of the coil wire:
           the 2 layers add up to 1.300 mm, the total is 1.200 mm (basis coil_wire_centre_to_skin_m): +0.100 mm, allowed +-0.05 mm
           cover: 0.800 mm (basis head_cover_thickness_m)
           wire-to-its-centre: 0.500 mm (basis coil_wire_diameter_m x 0.5)
FAIL   cad/head/head.stack.yaml::stack:skin-to-wire-centre
       from the skin side of the cover to the centre of the coil wire:
           layer glue is 0 mm thick (the bond line of the parameter library): every layer must be thicker than 0
```

**A stack or a pair that does not close is not adjusted to pass.** Its case stays failing, and its owner files a change request ([A change request](#a-change-request)).

### A board

**A board is written by its generator, `pcb/<board>/generate_board.py`, with `pcblib.writer`**: the circuit as data, and from it the schematic, the layout, the project file and the library of exactly the symbols and footprints that the board uses.

```python
from pcblib import footprints, symbols, writer

c = writer.Circuit("rc_lowpass", title="RC low-pass")
c.part("J1", symbols.connector(2), "IN", footprints.pin_header(1, 2), MPN="...")
c.part("R1", symbols.resistor(), "1k", footprints.chip("0603"), MPN="...")
c.part("C1", symbols.capacitor(), "100n", footprints.chip("0603", "C"), MPN="...")
c.net("IN", ("J1", "1"), ("R1", "1"))                 # every pin is on a net, or declared open
c.net("OUT", ("R1", "2"), ("C1", "1"))
c.net("GND", ("J1", "2"), ("C1", "2"))

b = writer.Board(c, width=30.0, height=16.0)          # mm from the top left corner of the outline
b.place("R1", 12.0, 6.0)
b.place("C1", 19.0, 8.0, rotation=270.0)
b.track("OUT", [b.pad("R1", "2"), b.pad("C1", "1")])  # b.pad gives the place of a pad
b.via("GND", (19.0, 11.5))
b.zone("GND", "B.Cu")                                 # a plane; KiCad fills it when it checks or exports
b.net_class("HV", ["DRAIN"], clearance=1.5)           # optional: more distance around some nets
writer.write(c, b, out)                               # the generator takes --out-dir
```

The folder then holds `<board>.kicad_sch`, `<board>.kicad_pcb`, `<board>.kicad_pro`, `<board>.kicad_sym`, `<board>.pretty/`, `sym-lib-table` and `fp-lib-table`; commit them all. The project names no library outside its folder, so it opens and passes KiCad's checks on a machine without a KiCad library package. What the library offers and what it does not do (it does not route; every part stands on the front side) is on [its page](../pcb/_lib/README.md). **What a board house can make is part of the project file**: `Board(copper_oz=1)` or `2`, with two or four layers, sets the smallest track, gap, ring, hole and distance to the edge that one usual board house states (`writer.HOUSE_LIMITS`, with the page and the day it was read), and KiCad's rule check fails what is below. **A part that can be placed the wrong way round has a mark** on the silkscreen, clear of its body: a bar at a cathode, a plus at a positive lead, a dot at pin 1. The writer refuses a diode, a polarised capacitor or a part of three or more pins on a pattern without one. The complete examples are `tests/fixtures/boards/rc_lowpass/` and `regulator/`; both pass ERC and DRC with nothing reported:

```
PASS   pcb/rc_lowpass/generate_board.py::content
       9 file(s) reproduced
PASS   pcb/rc_lowpass/rc_lowpass.kicad_sch::erc
       ERC by KiCad 10.0.9: 0 errors, 0 warnings
PASS   pcb/rc_lowpass/rc_lowpass.kicad_pcb::drc
       DRC by KiCad 10.0.9: 0 errors, 0 warnings
PASS   pcb/rc_lowpass/rc_lowpass.kicad_pcb::library
       1 footprint library used (rc_lowpass), 0 outside the repository
FAIL   pcb/rc_lowpass/rc_lowpass.kicad_sch::library
       symbol library 'Device' is not in sym-lib-table of the project: KiCad would look for it among the libraries of the machine
FAIL   pcb/rc_lowpass/generate_board.py::content
       rc_lowpass.kicad_sch: content differs from the committed file: regenerate it (python -m hwcheck regen --all) and commit it
```

- **KiCad files:** ERC, DRC and `::library` run on the top-level files, those named like the `.kicad_pro`. Sub-sheets are checked through their parent.
- **Declarations:** `pcb/<board>/hwcheck.yaml`, all optional:

```yaml
bom:
  file: bom/head/electronics.csv # the parts list of the unit that buys the parts of this board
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

With a `bom` section, `::fab` also holds the exported parts list of the board against that parts list of the unit: every part number of the board is on it, in sufficient number. (`mpn_field`, `parts` and `off_board` belong to the older route of a `generate_schematic.py` that writes a netlist, which gets a `::bom` case of its own.)

#### A fabrication set

**A board is finished with its fabrication set**: `fab/` beside the board, written by `python -m hwcheck regen pcb/<board>` (or `--all`) with `kicad-cli` and committed. It holds one Gerber file per layer, the drill files, the position file, the parts list and `MANIFEST.json`, which records the SHA-256 of the board file, of the schematic, of the project file and of every exported file. Never edit a file of the set; export it again.

```
PASS   pcb/rc_lowpass/rc_lowpass.kicad_pcb::fab
       9 Gerber layers (F.Cu, B.Cu, F.Paste, B.Paste, F.SilkS, B.SilkS, F.Mask, B.Mask, Edge.Cuts), 2 drill files, position file, parts list for 4 footprints; exported from the board as it is now
FAIL   pcb/rc_lowpass/rc_lowpass.kicad_pcb::fab
       fab/rc_lowpass-PTH.drl is missing
FAIL   pcb/rc_lowpass/rc_lowpass.kicad_pcb::fab
       the outline is open: 2 end(s) of a line on Edge.Cuts meet no other line, at (100, 100), (130, 100)
       the set is older than the board: rc_lowpass.kicad_pcb has changed since the export. Export it again (python -m hwcheck regen --all)
FAIL   pcb/rc_lowpass/rc_lowpass.kicad_pcb::fab
       footprints without a line in the parts list rc_lowpass-bom.csv: R1
```

"Older than the board" is told from the recorded hashes, not from the dates of the files, which a checkout sets anew. A board needs a schematic beside it: the parts list of the set is exported from the schematic. The outline is read from the lines, arcs, rectangles and circles that the board draws on `Edge.Cuts`.

#### A testbench

**A circuit that has to meet a number gets a testbench**: a schematic of its own, with the circuit, its sources and its loads, written like any other with `pcblib.writer` (a part without a footprint is not on a board; `sim=` sets KiCad's simulation fields). Put it in a folder of its own, `pcb/<board>/sim/`, with a `hwcheck.yaml` that declares what to run and what must hold:

**Write the circuit once.** A testbench whose parts are typed again proves something about the testbench and nothing about the board. So the circuit is a function in a file of its own beside the two generators, and both call it:

```python
# pcb/<board>/circuit.py
def low_pass(c, *, on_board):
    r, k = (footprints.chip("0603"), footprints.chip("0603", "C")) if on_board else (None, None)
    c.part("R1", symbols.resistor(), "1k", r, MPN="...")
    c.part("C1", symbols.capacitor(), "100n", k, MPN="...")
    c.net("IN", ("R1", "1"))
    c.net("OUT", ("R1", "2"), ("C1", "1"))
    c.net("GND", ("C1", "2"))

# pcb/<board>/sim/generate_testbench.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from circuit import low_pass

c = writer.Circuit("lowpass_tb", title="Testbench of the RC low-pass")
c.part("V1", symbols.source(), "AC 1", sim={"Device": "V", "Type": "DC", "Params": "dc=0 ac=1", "Pins": "1=+ 2=-"})
low_pass(c, on_board=False)
c.net("IN", ("V1", "1"))                             # a net is joined by calling it again
c.net("GND", ("V1", "2"))                            # the net GND is the reference node of the simulator
writer.write(c, None, out)
```

```yaml
sim:
  lowpass_tb.kicad_sch:
    board: ../rc_lowpass.kicad_sch                   # the circuit it stands for; or {waived: "<reason>"}
    analyses: ["ac dec 200 10 1Meg"]                 # commands of ngspice, run in this order
    measures:
      - id: corner
        meas: "ac corner when vdb(out)=-3.0103"      # ngspice's meas; its second word is a name for the reader
        requirement: REQ-FIX-001                     # the requirement the limit serves
        min: {value: 1576, unit: Hz, basis: {key: fixture_corner_min_Hz}}
        max: {value: 1607, unit: Hz, basis: {key: fixture_corner_max_Hz}}
```

The keys and the requirement of this example are those of the made-up basis of the fixture; a testbench of the device names a requirement and keys of the vendored design basis. A limit is written as every number of this repository that comes from the design basis: `{value, unit, basis}`, with `basis` a key or the words of a requirement ([The interfaces](#the-interfaces) has the rules). A limit that is not the number of the basis fails the case before anything runs, and so does a measured value with no limit. Values are compared in SI units.

`board` is required. A part that stands in both schematics, by its reference, must have the same value and, where both state one (`MPN`), the same part number; at least one part must stand in both. A passing report lists the parts that were compared and those that stand on one side only: read that list, because a part of the board that is missing from the testbench is not simulated.

The gate stores every measure under a result name of its own, so a measure that fails gives no value and cannot read that of another measure, of a net or of a constant of ngspice (`c` is the speed of light there). It follows that a measure cannot use the result of another one. A level relative to a maximum is prepared among the analyses: `"let rel = vdb(out) - vecmax(vdb(out))"`, then `when rel=-3.0103`. The measures run after all analyses and read the last one: give an `ac` and a `tran` analysis a testbench each (a measure of the other kind gives no value, and the case fails).

```
PASS   pcb/rc_lowpass/sim/lowpass_tb.kicad_sch::sim
       shared library ngspice.dll: corner 1591.55 within 1576 to 1607 (REQ-FIX-001)
       same value and part number as on the board: C1, R1; only in the testbench: V1; only on the board: J1, J2
FAIL   pcb/rc_lowpass/sim/lowpass_tb.kicad_sch::sim
       corner (REQ-FIX-001): measured 1591.55, limit at most 1500 (SI units)
FAIL   pcb/rc_lowpass/sim/lowpass_tb.kicad_sch::sim
       the testbench is not the circuit of rc_lowpass.kicad_sch:
           R1: value '1k' in the testbench, '47k' on the board
SKIP   pcb/rc_lowpass/sim/lowpass_tb.kicad_sch::sim
       ngspice not found: set the environment variable NGSPICE to the program or to its shared library, put ngspice on PATH, or install KiCad, which brings the library beside kicad-cli (runs the circuit testbenches)
```

The route was validated on that fixture: schematic, netlist exported by `kicad-cli`, ngspice 47 as KiCad's shared library, measured corner 1591.549 Hz against 1 / (2 pi R C) = 1591.549 Hz for 1 kOhm and 100 nF. The simulator runs in a process of its own. **Without a simulator the case is blocked, never passed**: a skip, and a failure under `--require-tools`.

Device cards live in `pcb/_lib/models`, each with the lines that say where it comes from ([its page](../pcb/_lib/models/README.md)):

```
PASS   pcb::models
       1 device cards in pcb/_lib/models, each with source, evidence and date
FAIL   pcb::models
       dtest.lib: its head does not state '* source: ...'
```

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
- A bought line needs a manufacturer part number, a vendor, a price with its currency and the day it was read (`YYYY-MM-DD`, not later than today), and a status. Its price is above zero, unless the line is `unverified`.
- `Status` says how the line was sourced, and the notes carry the evidence:
  - `verified-page`: the vendor's page was opened on the price date and showed this price. The notes give its address (`https://...`) and the lead time it showed: `lead time in stock`, `lead time 3 weeks`.
  - `quotation`: a written quotation. The notes name it and the request it answers, a file `docs/sourcing/request_<part>.md` copied from [the template](sourcing/TEMPLATE_request_for_quotation.md) and filled in: specification, quantity, acceptance test, delivery. A line whose request is missing, or still holds a placeholder of the template, fails.
  - `unverified`: nobody checked. Never enter a part number or a price that you did not read somewhere: mark the line `unverified`. Such a line is counted and listed at the head of the summary of its unit; it is never hidden.
- A small steel or ferrite body in the head states its volume in the notes: `magnetic volume 4.2 mm3`.

After any change, write the summaries and commit them:

```bash
python -m hwcheck bom --write-summary
```

This writes `bom/<unit>/SUMMARY.md` for every unit that has a parts list (`python -m hwcheck regen --all` does it too). A summary is generated and never merged by hand: after a merge of two packages that changed lists of one unit, run the command again. There is no total over the units until the release package writes one: two packages must not write one file.

### Regenerating

```bash
python -m hwcheck regen --all            # every generator, every fabrication set, the summaries
python -m hwcheck regen --all --check    # write nothing; exit 1 if a file would change
python -m hwcheck regen cad/head         # only what lies under a folder
```

`regen` runs every generator (`cad/**/generate_*.py`, `pcb/**/generate_*.py` and those of the fixtures), up to four at a time, copies what they write over the committed files, exports the fabrication set of every board with `kicad-cli`, and writes the summaries of the parts lists. It prints every file that changed and ends with a count:

```
changed: cad/head/cover.drawing.svg
3 generators, 0 fabrication sets: 1 changed files
```

On a tree that is up to date it says `0 changed files`. **After a new design basis this one command makes every drawing, board and table follow the keys**; look at what changed, and commit it. Run it also after a change of `cad/_lib` or `pcb/_lib`. A mesh (`.stl`) or a netlist (`.net`) is written only where a copy is committed already, and a STEP file is kept only when its data are the same up to the noise of the last digits. A folder that does not exist, or that holds no generator and no board, is an error (exit code 2), so that a mistyped name does not read as up to date. A generator or an export whose program is missing is reported as `BLOCKED` and the exit code is 2: the tree may then be out of date. The test `tests/harness/test_regen.py` runs the check on this repository, so a stale file fails the gate.

### A change request

A package that finds a requirement not met, a contradiction, or a design that should change files `spec/change-requests/CR-<package>-<nn>.yaml` and carries on with the value in force. Format and rules are on [the page of that folder](../spec/change-requests/README.md); `spec::change-requests` holds every request to the format. The case that showed the problem stays failing: there is no waiver.

```
PASS   spec::change-requests
       1 change requests: 1 open
FAIL   spec::change-requests
       CR-hw-head-mech-01.yaml: 'evidence' must list at least one {where, shows}: the case, record or file, and what it shows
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

After a new basis, run `python -m hwcheck regen --all`: the generators read the new numbers, and the drawings, boards and tables follow. `spec::interfaces`, `bom::rules`, the limits of the testbenches and the stacks then fail wherever a number or a wording of this repository no longer agrees with the basis. That is what they are for: correct the file here, never the copy.

### The exports of the twin

The twin writes what the hardware needs from its simulations into its folder `exports/hardware`: predictions per validation item, geometry tables, reference circuits, sequences and firmware vectors. Vendor the folder as a whole:

```bash
python -m hwcheck spec vendor-exports --from <twin>/exports/hardware \
    --commit <twin commit, or "uncommitted"> [--date <YYYY-MM-DD>]
```

This replaces `spec/twin_exports/` by the files of that folder, keeping its sub-folders, and writes [spec/EXPORTS.json](../spec/EXPORTS.json) with the commit, the date and one SHA-256 per file. Files that the twin no longer exports are removed. The new bundle and its record are written beside the old ones and take their place only when every file is there, so a write that fails part-way leaves the vendored bundle as it was. Text is stored with LF line endings; a type that `.gitattributes` marks as binary is stored byte for byte. Hidden files and tool folders of the twin are left out.

Never edit a vendored file. Read the bundle through the loader, which refuses a file that does not match its hash:

```python
from hwcheck import exports

blocks = exports.read_csv("geometry/plate_blocks.csv")    # one mapping per row
predicted = exports.load_yaml("predictions/S04.yaml")
```

No bundle has been vendored yet: the twin had no `exports/hardware` folder when this was written, so the paths above are examples and `spec::exports` does not appear in a run.

### The interfaces

[docs/wiring/interfaces.yaml](wiring/interfaces.yaml) describes the interfaces IF-01 to IF-12 of the design basis: the two sides, what the interface carries, its connector, its conductors and its limits. Wiring pages, boards and cables are drawn against this file. These rules keep it from drifting:

- **A number is written as `{value, unit, basis}` and nowhere else.** `basis` is `{key: <key of the design basis>}`, with `index` for one entry of a list, or `{requirement: REQ-..., text: <the words of that requirement which state the number>}`.
- **Against a key, value and unit are checked.** The unit must be one of the quantity that the name of the key ends in: volts for `_V`, metres or millimetres for `_m`, `count` for `_count`, `1` or `%` for a key that ends in no unit. So 600 A is refused for a key in volts although the number is the same. The value must be the value of the key in that unit: as it is, or rounded to the digits written with at least three significant digits and within 0.5 % (2.19 MHz for 2,186,000 Hz; not 27 mm for 26.9 mm). The value of a limit, a key with `_max` or `_min` in its name, is written in full and never rounded, because which way is the safe one depends on what the limit is for.
- **Against words, the number, its sign and its unit are checked.** The words must stand in the requirement as a whole, not inside a longer number or name (`6 A` does not stand in `+-0.6 A`), and state exactly the number written, with a lone minus sign and an exponent read as part of it. The unit written must be the one that follows the number in the requirement; where none follows, it is the unit of the requirement, and where that has none the number is a `count` or a pure number, `1`. With `field: tolerance` the words are those of the tolerance of the requirement. With `product: true` the words have the form `2 x 107 N` and the value is their product: this is how a load is stated together with the safety factor that its requirement asks for.
- **A name that carries digits** (a cable type, a part) is written as `{designation, basis}` and must stand, as a whole name, in the text it names.
- **Other text holds no digits**, except in the names of interfaces, requirements, validation items, ports and the fields B0 and B1, **and none of the number words zero to twelve.**
- **The form is fixed.** Every interface has its title, two different sides, packages, requirements, what it carries, a connector, conductors and limits. A conductor has `id`, `kind` and `signals`; a limit is a number with `id` and `what`; no identifier stands twice in an interface and no key twice in a mapping, so a block that a merge doubled is refused and does not silently replace the first.

```yaml
limits:
  - id: length
    what: length of the tether
    value: 2.0
    unit: m
    basis: {key: sys_tether_length_m}
  - id: cube-retention
    what: force on any cube that its bond holds at least
    value: 214
    unit: N
    basis: {requirement: REQ-PLT-011, text: "2 x 107 N on any cube", product: true}
```

`python -m hwcheck spec interfaces` checks the file and lists the interfaces with the count of numbers in each; `--json` may stand before or after `interfaces`. The design basis names no connector type, so each `connector` says which package chooses it and within which limits. What the interface table of the basis states with no key and no requirement in its machine-readable file is listed under `open` and not repeated, because a number that cannot be checked does not belong in this file: the diameter of the coupling cable, the number of ground points in the head and the impedance of the receive line.

What the check does not do: it cannot know which numbers of the design basis belong in the file, so a limit that is left out is not missed (the design rule `test_interfaces_file.py` pins the conductors and limits that are there, and who adds one adds its name). It reads only the usual spelling of a number: "a pair of" and "both" pass. And where words are followed by a unit it does not know (`dBc/Hz`), the number is taken as a pure number.

## Line endings

`.gitattributes` makes git store and check out all text with LF on every system. A Windows checkout made before that file existed still holds CRLF, and `hygiene::line-endings` says so. To refresh it, first commit your work: the first command below deletes the affected files from the working folder, and the second writes them back from the index. In Git Bash:

```bash
git ls-files --eol | grep 'w/crlf' | cut -f2 | xargs -r -d '\n' rm --
git checkout-index --all
git add --renormalize .
```

`git status` is clean afterwards and the files hold LF. Run again, the three commands change nothing.

## CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs on `ubuntu-latest`: on a push to `main`, on every pull request, and when started by hand for any other branch (*Actions*, *CI*, *Run workflow*). It installs OpenSCAD and ngspice from Ubuntu's archive, KiCad from the KiCad project's package archive and PlatformIO with pip, creates the environment with uv as above (with the kernel), and runs `python -m pytest -q --require-tools`.

The job has a time limit of 30 minutes. The gate itself took about 3 to 12 minutes on the development machine with every program present (Windows, one process), depending on what else ran there: 3 minutes 13 seconds on a quiet machine and 12 minutes 14 seconds on a busy one with 968 tests, 6 minutes 28 seconds with the 1050 tests of today: the tests of the harness, which run the real programs on the fixtures, are nearly all of it, and the fixtures render and export in seconds. The limit leaves room for the installation of the programs, which was not measured, and has to be raised when designs with long renders arrive: a model that needs more than its `render_timeout_s` (default 300 s) fails its own case first.

> [!NOTE]
> The workflow has not run on GitHub yet. The steps that create the environment and run the gate are commands that were run on a development machine, with all programs and the kernel, on Windows. The `apt` step that installs OpenSCAD, KiCad and ngspice was run nowhere: the package and archive names of OpenSCAD and KiCad were checked on the vendors' pages, and that of ngspice is the name Ubuntu's archive uses. Whether the kernel installs on the runner, whether KiCad's exports are the same bytes there as on Windows, and the behaviour of the programs on the runner are unverified until the first run. If an export differs there, `tests/harness/test_regen.py` and the comparison of the committed fabrication set say so.

## What this gate covers of the design basis

The design basis names this gate as its validation item S24 and assigns twelve requirements to it. The gate can hold a requirement only as far as a file exists to hold it against. Today:

| Requirement | What the gate does today | What is still to come |
|---|---|---|
| REQ-ELE-004, retired electronics | **Checked in full**: the retired boards and firmware are gone and a design rule keeps them out | – |
| REQ-SYS-009, single source of numbers | The basis is vendored with its hash; the interface file and the parts-list rules are tied to it number by number | every generator reads the basis (`::spec-source`): no generator exists yet |
| REQ-SYS-004, not in the head | A rule per item on every parts list of the head, with an example for every name it knows; no steel fastener in IF-02 | no parts list of the head exists yet; what words cannot find is for T-V7 |
| REQ-SHM-007, Hall sensors | No Hall sensor in a design file or on a parts list of a unit | – until designs exist |
| REQ-ELE-001, shim and lock controller | The channels and currents of IF-10 are those of the basis; no Hall array | driver board, and firmware that builds in CI for the board named |
| REQ-RCV-005, REQ-ELE-002, front end in the head | No switching converter on a parts list of the head | the board itself |
| REQ-RCV-009, console | The console of IF-05 is the one the basis names; the parts list and the wiring page of the base unit name it (`tests/base_unit`) | the board itself |
| REQ-SAF-008, supply and data link | IF-05 carries the number of means of patient protection, tied to the words of the requirement; `docs/wiring/supplies.md` names the parts | the certificate of the transformer, and the bench test T-V13 |
| REQ-LAS-002, interlocks | The switch count of IF-10 is that of the basis | the interlock board |
| REQ-ELE-005, microwave chain | The port and the circulator band of IF-11 are those of the basis | the bought modules, with verified lines |
| REQ-ELE-006, independent trips | – | the two boards that act without a processor |

The gate **cannot** see whether the physics and the design are right. That needs the simulations of the twin, whose results arrive here as vendored exports, a data sheet, or a judgement; and in the end a measurement, which nobody has made.

### The audit of 2026-12-28

The audit found the old designs wrong in ways the gate could show (39 cases: generators that typed numbers in and wrote platform-dependent line endings, a jig that could not be assembled, a housing in two unconnected bodies, sealed voids, parts lists that contradicted the drawings, schematic generators that stopped before writing a netlist, firmware that did not build) and in ways it could not (the operating point of the maser, the resonator sizing, the sensors and the control loop, the noise budget). The design basis answers both kinds by replacing the concept, and this repository follows it: the old designs are removed, not repaired.
