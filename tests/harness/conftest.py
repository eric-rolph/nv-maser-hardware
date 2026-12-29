"""Helpers for the self-tests of hwcheck: throw-away repositories and tools."""

from __future__ import annotations

import os
import sys
import textwrap
from pathlib import Path

import pytest

from hwcheck.core import Context, ToolMissing
from hwcheck.pytest_plugin import require_tools
from hwcheck.tools import ToolLocator


def write(path: Path, content: str | bytes) -> Path:
    """Write a file with LF line endings, creating its folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def make_repo(tmp_path):
    """``make_repo({"cad/x/a.scad": "..."})`` -> the root of a scratch repository."""

    def make(files: dict[str, str | bytes] | None = None) -> Path:
        root = tmp_path / "repo"
        root.mkdir(exist_ok=True)
        for name, content in (files or {}).items():
            write(root / name, content)
        return root

    return make


@pytest.fixture
def context():
    """``context(root, openscad=[...])`` -> a Context, closed after the test.

    Each tool is absent unless a command is given for it, so that a self-test
    never depends on what is installed on the machine.
    """
    opened: list[Context] = []

    def make(root: Path, *, require_tools: bool = False, **commands) -> Context:
        overrides: dict[str, list[str] | None] = dict.fromkeys(
            ("openscad", "kicad-cli", "pio", "ngspice", "build123d")
        )
        for key, command in commands.items():
            overrides[key.replace("_", "-")] = command
        ctx = Context(root, require_tools=require_tools, tools=ToolLocator(overrides), jobs=2)
        opened.append(ctx)
        return ctx

    yield make
    for ctx in opened:
        ctx.close()


@pytest.fixture
def stub_tool(tmp_path):
    """``stub_tool("name", "python source")`` -> a command that runs that source.

    Stands in for OpenSCAD, kicad-cli or PlatformIO, so the handling of their
    output, exit codes and time limits is tested without the real programs.
    """

    def make(name: str, source: str) -> list[str]:
        script = write(tmp_path / "stubs" / f"{name}.py", source)
        return [sys.executable, str(script)]

    return make


@pytest.fixture
def only_on_path(monkeypatch, tmp_path):
    """``only_on_path("gcc", "g++")`` -> ``PATH`` holds these programs and nothing else."""

    def make(*names: str) -> Path:
        folder = tmp_path / f"path-{len(list(tmp_path.glob('path-*')))}"
        folder.mkdir()
        for name in names:
            program = folder / (name + (".cmd" if os.name == "nt" else ""))
            program.write_text("@exit /b 0\r\n" if os.name == "nt" else "#!/bin/sh\nexit 0\n")
            program.chmod(0o755)
        monkeypatch.setenv("PATH", str(folder))
        return folder

    return make


@pytest.fixture
def real_tool(request):
    """``real_tool("openscad")`` -> the installed program's command.

    The test is skipped when the program is missing, or fails under
    ``--require-tools``, exactly as the gate treats a missing program.
    """
    locator = ToolLocator()

    def get(key: str) -> list[str]:
        try:
            return locator.command(key)
        except ToolMissing as exc:
            if require_tools(request.config):
                pytest.fail(f"a required tool is missing: {exc}", pytrace=False)
            pytest.skip(str(exc))

    return get


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def with_basis(tmp_path):
    """``with_basis(root, {"x_m": 0.001})`` vendors a small made-up design basis into ``root``."""
    from hwcheck import spec

    def make(root: Path, values: dict | None = None, basis_id: str = "DB-FIXTURE") -> Path:
        source = tmp_path / "twin-basis" / "design_basis.yaml"
        lines = [f'basis_id: "{basis_id}"'] + [f"{key}: {value!r}" for key, value in (values or {}).items()]
        write(source, "\n".join(lines) + "\n")
        spec.vendor(source, commit="uncommitted", date="2026-12-29", root=root)
        return root

    return make


@pytest.fixture
def copy_fixture():
    """``copy_fixture(root, "cad/plate", "cad/plate")`` copies a fixture folder into a scratch repository."""
    import shutil

    def make(root: Path, fixture: str, target: str) -> Path:
        shutil.copytree(FIXTURES / fixture, root / target, dirs_exist_ok=True)
        return root / target

    return make


@pytest.fixture
def real_basis():
    """``real_basis(root)`` copies the vendored design basis of this repository into ``root``."""
    import shutil

    def make(root: Path) -> Path:
        (root / "spec").mkdir(parents=True, exist_ok=True)
        for name in ("design_basis.yaml", "SOURCE.json"):
            shutil.copyfile(REPO / "spec" / name, root / "spec" / name)
        return root

    return make
