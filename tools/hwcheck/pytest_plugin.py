"""pytest plugin: every hwcheck case of a repository becomes one test.

Switch it on in ``tests/conftest.py``::

    pytest_plugins = ["hwcheck.pytest_plugin"]

A test module then names its area and asks for the ``case`` argument::

    AREA = "cad"

    def test_cad(case, gate):
        gate(case)

The cases are discovered from the artefacts of the repository (the pytest
root directory). A case listed in ``tests/known_defects.yaml`` is marked
``xfail(strict=True, raises=CheckFailed, reason="AUDIT: ...")``:

* it fails as recorded: reported as xfailed, the gate stays green;
* it passes: strict xfail fails the gate until the entry is deleted;
* it fails for another reason, or its tool is required and missing: a
  plain failure, because only the recorded failure is expected.

A check whose external program is missing is skipped with the reason, or
fails with ``--require-tools``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from . import known, runner
from .core import Case, CheckFailed, Context, ToolMissing
from .tools import ToolLocator


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--require-tools",
        action="store_true",
        default=False,
        help="fail, instead of skipping, when OpenSCAD, kicad-cli or PlatformIO is missing "
        "(also switched on by HWCHECK_REQUIRE_TOOLS=1)",
    )


def require_tools(config: pytest.Config) -> bool:
    env = os.environ.get("HWCHECK_REQUIRE_TOOLS", "").strip().lower()
    return bool(config.getoption("--require-tools")) or env in ("1", "true", "yes", "on")


def pytest_report_header(config: pytest.Config) -> list[str]:
    tools = ", ".join(f"{name}: {version}" for name, version in ToolLocator().describe().items())
    mode = "missing tools fail" if require_tools(config) else "missing tools skip"
    return [f"hwcheck tools: {tools} ({mode})"]


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "case" not in metafunc.fixturenames:
        return
    root = Path(metafunc.config.rootpath)
    registry = known.load(root)
    params = []
    for case in runner.collect(root, [metafunc.module.AREA]):
        entry = registry.get(case.id)
        marks = []
        if entry is not None:
            marks.append(pytest.mark.xfail(strict=True, raises=CheckFailed, reason=entry.reason))
        params.append(pytest.param(case, id=case.id, marks=marks))
    metafunc.parametrize("case", params)


@pytest.fixture(scope="session")
def repo(request: pytest.FixtureRequest) -> Path:
    """The repository under test: the pytest root directory."""
    return Path(request.config.rootpath)


@pytest.fixture(scope="session")
def hw(request: pytest.FixtureRequest, repo: Path):
    """The run context of the gate: one per session, so renders are shared."""
    with Context(repo, require_tools=require_tools(request.config)) as ctx:
        yield ctx


@pytest.fixture(scope="session")
def known_defects(repo: Path) -> dict[str, known.KnownDefect]:
    return known.load(repo)


@pytest.fixture
def gate(hw: Context, known_defects: dict[str, known.KnownDefect]):
    """Run one case with the gate's rules for tools and known defects."""

    def run(case: Case) -> None:
        entry = known_defects.get(case.id)
        missing: ToolMissing | None = None
        failure: CheckFailed | None = None
        try:
            case.execute(hw)
        except ToolMissing as exc:
            missing = exc
        except CheckFailed as exc:
            failure = exc
        if missing is not None:
            if hw.require_tools:
                pytest.fail(f"a required tool is missing: {missing}", pytrace=False)
            pytest.skip(str(missing))
        if failure is None:
            return
        if entry is None:
            pytest.fail(str(failure), pytrace=False)
        if not entry.explains(str(failure)):
            pytest.fail(
                "this case has a known defect, but it fails for a different reason "
                f"(expected a message matching {entry.match!r}):\n{failure}",
                pytrace=False,
            )
        # The recorded failure: the strict xfail marker accounts for it.
        raise failure

    return run
