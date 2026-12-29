"""The repository is laid out by unit, the retired designs are gone, and every folder has an owner."""

import re
import shutil

import pytest
import yaml
from rules_support import PACKAGES, RETIRED_PACKAGES

from hwcheck import bom, core, interfaces, known, runner
from hwcheck.core import Context

# The design folders of the retired concept (REQ-ELE-004 and the rebuild plan).
REMOVED = (
    "cad/cavity",
    "cad/gradient-coils",
    "cad/imaging-magnet",
    "cad/maser-halbach",
    "cad/probe-housing",
    "pcb/rf-coil",
    "pcb/shimming-controller",
    "pcb/signal-chain",
    "firmware/shimming-controller",
    "bom/electronics",
    "bom/mechanical",
    "bom/optical",
)
REMOVED_FILES = (
    "assembly/phase1-maser-assembly.md",
    "calibration/halbach_16seg_precision_ref.npz",
    "calibration/halbach_16seg_split_3d_50mt_ref.npz",
    "calibration/halbach_24seg_precision_ref.npz",
    "calibration/ideal_b0_50mt_ref.npz",
)

# Folder -> the one package that owns it, as the rebuild plan assigns it.
OWNERS = {
    "cad/head": "hw-head-mech",
    "cad/head-magnet": "hw-head-mech",
    "cad/test-fixtures": "hw-head-mech",
    "cad/maser-magnet": "hw-maser-magnet",
    "cad/maser-resonator": "hw-maser-module",
    "cad/maser-optics": "hw-maser-module",
    "cad/maser-enclosure": "hw-maser-module",
    "cad/_lib": "hw-gate",
    "pcb/_lib": "hw-gate",
    "pcb/head-frontend": "hw-head-electronics",
    "pcb/tank-card": "hw-head-electronics",
    "pcb/gradient-board": "hw-head-electronics",
    "pcb/e-screen": "hw-head-electronics",
    "pcb/base-safety": "hw-base-safety",
    "pcb/base-gain": "hw-base-safety",
    "pcb/maser-interlock": "hw-base-safety",
    "pcb/maser-driver": "hw-maser-driver",
    "firmware/maser-controller": "hw-maser-firmware",
    "software/console": "hw-software",
}
# Folders whose files belong to different packages: the README has one row per file.
SHARED = {
    "bom/head": {"hw-head-mech", "hw-head-electronics"},
    "bom/base-unit": {"hw-base-unit", "hw-base-safety"},
    "bom/maser-module": {
        "hw-maser-module",
        "hw-maser-magnet",
        "hw-base-safety",
        "hw-maser-driver",
        "hw-maser-detect",
    },
    "bom/test-equipment": {"hw-maser-detect", "hw-procedures-head", "hw-procedures-maser"},
    "assembly": {
        "hw-foundation",
        "hw-procedures-head",
        "hw-procedures-maser",
        "hw-head-mech",
        "hw-maser-magnet",
    },
    "cad/assemblies": {
        "hw-gate",
        "hw-head-mech",
        "hw-maser-module",
        "hw-maser-magnet",
        "hw-base-unit",
    },
    "docs/sourcing": {
        "hw-gate",
        "hw-head-mech",
        "hw-maser-module",
        "hw-maser-magnet",
        "hw-head-electronics",
        "hw-base-unit",
        "hw-base-safety",
        "hw-maser-driver",
        "hw-maser-detect",
    },
    "docs/wiring": {
        "hw-foundation",
        "hw-gate",
        "hw-head-electronics",
        "hw-base-unit",
        "hw-base-safety",
        "hw-maser-driver",
        "hw-maser-detect",
    },
    "verification": {"hw-software", "hw-procedures-head", "hw-procedures-maser", "hw-release"},
}
_OWNER_LINE = re.compile(r"^Owner package: `(hw-[a-z-]+)`$", re.MULTILINE)
_PACKAGE = re.compile(r"`(hw-[a-z-]+)`")
_REQUIREMENT = re.compile(r"\bREQ-[A-Z]{3}-\d{3}\b")
_INTERFACE = re.compile(r"\bIF-\d{2}\b")


def test_no_file_is_left_under_the_twelve_removed_design_folders(tracked):
    assert len(REMOVED) == 12
    left = [name for name in tracked if name.startswith(tuple(folder + "/" for folder in REMOVED))]
    assert left == []
    assert [name for name in tracked if name in REMOVED_FILES] == []
    assert [name for name in tracked if name.endswith("/.gitkeep")] == []


def test_the_known_defect_list_is_empty(repo):
    assert known.load(repo) == {}, "never add an entry: fix the design, or leave the case failing"


def test_the_rule_files_of_the_gate_exist_and_are_declared_required(repo):
    """Deleting one must not pass unseen, in pytest or in 'hwcheck all'."""
    assert (repo / bom.RULES_PATH).is_file()
    assert (repo / interfaces.PATH).is_file()
    # Declared in pyproject.toml, their cases exist without the files, and fail.
    assert set(core.required_files(repo)) == {bom.RULES_PATH, interfaces.PATH}


def test_without_a_rule_file_the_whole_gate_fails(scratch_copy):
    """'python -m hwcheck all' on a copy of this repository that lost a rule file."""
    for lost, case_id in ((interfaces.PATH, "spec::interfaces"), (bom.RULES_PATH, "bom::rules")):
        root = scratch_copy("spec", "pyproject.toml", bom.RULES_PATH, interfaces.PATH)
        (root / lost).unlink()
        with Context(root) as ctx:
            outcomes = runner.run(runner.collect(root, ["spec", "bom"]), ctx, {})
        failed = [outcome.case_id for outcome in outcomes if outcome.status == runner.FAIL]
        assert failed == [case_id], lost
        shutil.rmtree(root)


@pytest.mark.parametrize("folder", sorted(OWNERS))
def test_a_folder_of_one_package_names_it_and_its_requirements(repo, basis, folder):
    text = (repo / folder / "README.md").read_text(encoding="utf-8")
    assert _OWNER_LINE.findall(text) == [OWNERS[folder]]
    assert OWNERS[folder] in PACKAGES
    cited = set(_REQUIREMENT.findall(text))
    assert cited, "the page names the requirements the folder will meet"
    assert cited <= set(basis["requirements"]), sorted(cited - set(basis["requirements"]))
    assert "## When it is finished" in text


@pytest.mark.parametrize("folder", sorted(SHARED))
def test_a_shared_folder_names_an_owner_for_every_file(repo, basis, folder):
    text = (repo / folder / "README.md").read_text(encoding="utf-8")
    assert "Owner packages: by file, see the table." in text
    rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("| `") or line.startswith("| every other `")
    ]
    assert rows, "one row per file: | file | owner package | holds |"
    owners, files = set(), []
    for file, owner, _holds in rows:
        named = set(_PACKAGE.findall(owner))
        assert named or owner == "generated", f"{file}: no owner package"
        assert named <= set(PACKAGES), named
        owners |= named
        files += re.findall(r"`([^`]+)`", file)
    assert owners == SHARED[folder]
    assert len(files) == len(set(files)), "a file is listed once and has one owner at a time"
    cited = set(_REQUIREMENT.findall(text))
    assert cited and cited <= set(basis["requirements"])


def test_the_folders_of_the_layout_are_all_there_and_owned_once():
    folders = [*OWNERS, *SHARED]
    assert len(folders) == len(set(folders)) == 28
    # No folder of one package lies inside the folder of another.
    for one in folders:
        for other in folders:
            assert one == other or not one.startswith(other + "/")


def test_every_package_named_as_owner_is_a_package_of_the_plan(repo, tracked):
    for name in tracked:
        if name.endswith("README.md") and name != "README.md":
            text = (repo / name).read_text(encoding="utf-8")
            for line in text.splitlines():
                if line.startswith("Owner package"):
                    assert set(_PACKAGE.findall(line)) <= set(PACKAGES), name


def test_no_page_names_a_package_of_the_first_plan(repo, texts):
    """The plan was revised: a key that it no longer has must not be left in any text."""
    retired = re.compile(r"(?<![a-z-])(" + "|".join(RETIRED_PACKAGES) + r")(?![a-z-])")
    left = [
        (name, match.group(0))
        for name, text in texts.items()
        if not name.startswith("tests/design_rules/")
        for match in retired.finditer(text)
    ]
    assert left == []


@pytest.mark.parametrize("area", ["cad", "pcb", "firmware", "software"])
def test_every_design_folder_has_a_page_that_names_its_owner(repo, area):
    """Also a folder that a later package adds: its page names a package of the plan."""
    for folder in sorted(path for path in (repo / area).iterdir() if path.is_dir()):
        name = f"{area}/{folder.name}"
        page = folder / "README.md"
        assert page.is_file(), f"{name} has no README.md that names its owner package"
        text = page.read_text(encoding="utf-8")
        owners = set(_OWNER_LINE.findall(text))
        if not owners:
            assert "Owner packages: by file, see the table." in text, name
            owners = {
                key
                for line in text.splitlines()
                if line.startswith("| `") or line.startswith("| every other `")
                for key in _PACKAGE.findall(line.split("|")[2])
            }
        assert owners and owners <= set(PACKAGES), (name, owners)


def test_the_interfaces_a_page_names_exist(repo):
    doc = yaml.safe_load((repo / interfaces.PATH).read_text(encoding="utf-8"))
    for folder in (*OWNERS, *SHARED):
        text = (repo / folder / "README.md").read_text(encoding="utf-8")
        assert set(_INTERFACE.findall(text)) <= set(doc["interfaces"]), folder


def test_the_packages_of_an_interface_are_packages_of_the_plan(repo):
    doc = yaml.safe_load((repo / interfaces.PATH).read_text(encoding="utf-8"))
    for ident, entry in doc["interfaces"].items():
        assert set(entry["packages"]) <= set(PACKAGES), ident


@pytest.mark.parametrize("kind", ["pcb", "cad"])
def test_the_pages_say_when_a_board_or_a_machined_part_is_not_finished(repo, kind):
    """A board without layout, or a machined part without drawing, is not finished."""
    wanted = {
        "pcb": "**A board without a layout is not finished**",
        "cad": "**A machined part without a drawing or an exchange file is not finished**",
    }[kind]
    pages = [f for f in OWNERS if f.startswith(kind + "/") and not f.endswith("/_lib")]
    assert len(pages) == {"pcb": 8, "cad": 7}[kind]
    for folder in pages:
        assert wanted in (repo / folder / "README.md").read_text(encoding="utf-8"), folder


def test_ci_runs_the_gate_with_every_tool_required(repo):
    workflow = (repo / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "python -m pytest -q --require-tools" in workflow
