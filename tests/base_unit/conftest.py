"""Fixtures of the tests of the base unit (package hw-base-unit)."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys

import pytest

from hwcheck import spec
from hwcheck.pytest_plugin import require_tools
from hwcheck.tools import ToolLocator

FOLDERS = ("cad/base-unit", "pcb/gradient-amp")


def _load(repo, path: str):
    """Import a file of the repository under its own name."""
    for folder in FOLDERS:
        if str(repo / folder) not in sys.path:
            sys.path.insert(0, str(repo / folder))
    name = path.rsplit("/", 1)[1].removesuffix(".py")
    if name in sys.modules:
        return sys.modules[name]
    module_spec = importlib.util.spec_from_file_location(name, repo / path)
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[name] = module
    module_spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def basis(repo):
    return spec.load(repo)


@pytest.fixture(scope="session")
def params(repo):
    return _load(repo, "cad/base-unit/params.py")


@pytest.fixture(scope="session")
def channel(repo, params):
    return _load(repo, "pcb/gradient-amp/channel.py")


@pytest.fixture(scope="session")
def characterise(repo, channel):
    return _load(repo, "pcb/gradient-amp/characterise.py")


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
