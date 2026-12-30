"""Fixtures of the tests of the base unit (package hw-base-unit)."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from hwcheck import spec
from hwcheck.pytest_plugin import require_tools
from hwcheck.tools import ToolLocator

FOLDERS = ("cad/base-unit", "pcb/gradient-amp")
# Scripts whose own name another package may use too; they are loaded under a longer one.
SCRIPTS = ("generate_budget", "check_upstream")


def _load(repo, path: str):
    """Import a file of this package, and refuse another module that has its name."""
    for folder in FOLDERS:
        if str(repo / folder) not in sys.path:
            sys.path.insert(0, str(repo / folder))
    stem = path.rsplit("/", 1)[1].removesuffix(".py")
    name = f"base_unit_script_{stem}" if stem in SCRIPTS else stem
    if name in sys.modules:
        module = sys.modules[name]
        if Path(module.__file__).resolve() != (repo / path).resolve():
            raise ImportError(f"{name} is already loaded from {module.__file__}, not from {path}")
        return module
    module_spec = importlib.util.spec_from_file_location(name, repo / path)
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[name] = module
    module_spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def load(repo):
    """``load("cad/base-unit/base_unit_params.py")`` -> the module of that file."""
    return lambda path: _load(repo, path)


@pytest.fixture(scope="session")
def basis(repo):
    return spec.load(repo)


@pytest.fixture(scope="session")
def params(repo):
    return _load(repo, "cad/base-unit/base_unit_params.py")


@pytest.fixture(scope="session")
def channel(repo, params):
    return _load(repo, "pcb/gradient-amp/gradient_channel.py")


@pytest.fixture(scope="session")
def characterise(repo, channel):
    return _load(repo, "pcb/gradient-amp/gradient_characterise.py")


@pytest.fixture(scope="session")
def check_upstream(repo):
    return _load(repo, "pcb/gradient-amp/check_upstream.py")


@pytest.fixture(scope="session")
def budgets(repo, params):
    return _load(repo, "cad/base-unit/generate_budget.py")


@pytest.fixture(scope="session")
def budget(repo):
    return json.loads((repo / "cad/base-unit/budget.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def results(repo):
    return json.loads((repo / "pcb/gradient-amp/results.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def lines(repo):
    """``lines("supplies")`` -> the rows of ``bom/base-unit/supplies.csv``."""

    def read(name: str) -> list[dict[str, str]]:
        with (repo / f"bom/base-unit/{name}.csv").open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    return read


@pytest.fixture
def ngspice(request):
    """Skip without a simulator, fail under --require-tools."""
    if ToolLocator().describe().get("ngspice", "missing") == "missing":
        if require_tools(request.config):
            pytest.fail("a required tool is missing: ngspice not found")
        pytest.skip("ngspice not found")
