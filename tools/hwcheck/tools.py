"""Finding the external programs: OpenSCAD, kicad-cli, PlatformIO and ngspice.

Each program is looked up first through its environment variable and then
on ``PATH``. Nothing else is searched, so a run says exactly which program it
used and no machine-specific path lives in this repository.

Two tools are found in another way as well:

``ngspice``
    The circuit simulator. Between the environment variable ``NGSPICE`` and
    ``PATH``, the shared library that KiCad installs is looked for beside
    ``kicad-cli`` (``ngspice.dll``, ``libngspice.so``, ``libngspice.dylib``),
    and after ``PATH`` the shared library that the system knows. The command
    is one path: a program, or a library (told by its name).
``build123d``
    The solid-modelling kernel, a Python package of the environment that runs
    the gate (the optional group ``cad`` of ``pyproject.toml``). It is found
    by its import name and has no environment variable.
"""

from __future__ import annotations

import ctypes.util
import dataclasses
import importlib.metadata
import importlib.util
import os
import shutil
import sys
from pathlib import Path

from .core import ToolMissing, child_env, run_process


@dataclasses.dataclass(frozen=True)
class ToolSpec:
    key: str
    env_var: str
    names: tuple[str, ...]
    version_args: tuple[str, ...]
    purpose: str


TOOLS: dict[str, ToolSpec] = {
    "openscad": ToolSpec(
        key="openscad",
        env_var="OPENSCAD",
        names=("openscad", "openscad-nightly"),
        version_args=("--version",),
        purpose="renders .scad models to STL",
    ),
    "kicad-cli": ToolSpec(
        key="kicad-cli",
        env_var="KICAD_CLI",
        names=("kicad-cli", "kicad-cli-nightly"),
        version_args=("version",),
        purpose="runs ERC on schematics and DRC on boards",
    ),
    "pio": ToolSpec(
        key="pio",
        env_var="PIO",
        names=("pio", "platformio"),
        version_args=("--version",),
        purpose="builds and tests the firmware projects",
    ),
    "ngspice": ToolSpec(
        key="ngspice",
        env_var="NGSPICE",
        names=("ngspice",),
        version_args=("--version",),
        purpose="runs the circuit testbenches",
    ),
}

# Python packages that a check needs and that are not installed with the gate:
# {key: (import names that must all be there, distribution, how to get it)}.
MODULES: dict[str, tuple[tuple[str, ...], str, str]] = {
    "build123d": (
        ("build123d",),
        "build123d",
        'install the optional group "cad" into the environment of the gate '
        '(uv pip install -e ".[cad]"): the solid-modelling kernel that writes and '
        "reads the STEP files of machined parts",
    ),
}
# File names of the ngspice shared library, as KiCad and the systems install it.
_NGSPICE_LIBRARIES = ("ngspice.dll", "libngspice.so", "libngspice.so.0", "libngspice.dylib")


def is_library(path: str) -> bool:
    """True when ``path`` names a shared library and not a program."""
    name = Path(path).name.lower()
    return name.endswith((".dll", ".dylib")) or ".so" in name


class ToolLocator:
    """Resolves a tool key to the command that starts it.

    ``overrides`` maps a key to an argument list (used by the tests to put a
    stand-in program in place) or to ``None`` (the tool is treated as absent).
    """

    def __init__(self, overrides: dict[str, list[str] | None] | None = None) -> None:
        self._overrides = dict(overrides or {})
        self._found: dict[str, list[str] | ToolMissing] = {}
        self._versions: dict[str, str] = {}

    def command(self, key: str) -> list[str]:
        """The argument list that starts the tool; raises :class:`ToolMissing`."""
        if key not in self._found:
            self._found[key] = self._locate(key)
        found = self._found[key]
        if isinstance(found, ToolMissing):
            raise found
        return list(found)

    def available(self, key: str) -> bool:
        try:
            self.command(key)
        except ToolMissing:
            return False
        return True

    def _locate(self, key: str) -> list[str] | ToolMissing:
        if key in self._overrides:
            override = self._overrides[key]
            if override is None:
                return ToolMissing(key, "disabled for this run")
            return list(override)
        if key in MODULES:
            names, _, hint = MODULES[key]
            if all(_importable(name) for name in names):
                return [sys.executable]
            return ToolMissing(key, hint)
        spec = TOOLS[key]
        configured = os.environ.get(spec.env_var, "").strip().strip('"')
        if configured:
            path = Path(configured).expanduser()
            if path.is_file():
                return [str(path)]
            on_path = shutil.which(configured)
            if on_path:
                return [on_path]
            return ToolMissing(
                key,
                f"the environment variable {spec.env_var} is set, but it does not "
                "name an existing program",
            )
        if key == "ngspice":
            beside = self._ngspice_beside_kicad()
            if beside:
                return [beside]
        for name in spec.names:
            on_path = shutil.which(name)
            if on_path:
                return [on_path]
        if key == "ngspice":
            known = ctypes.util.find_library("ngspice")
            if known:
                return [known]
            return ToolMissing(
                key,
                f"set the environment variable {spec.env_var} to the program or to its "
                f"shared library, put {' or '.join(spec.names)} on PATH, or install KiCad, "
                f"which brings the library beside kicad-cli ({spec.purpose})",
            )
        return ToolMissing(
            key,
            f"set the environment variable {spec.env_var} to the program, or put "
            f"{' or '.join(spec.names)} on PATH ({spec.purpose})",
        )

    def _ngspice_beside_kicad(self) -> str | None:
        """The shared library that KiCad installs in the folder of ``kicad-cli``."""
        try:
            kicad = Path(self.command("kicad-cli")[0])
        except ToolMissing:
            return None
        for folder in (kicad.parent, kicad.parent.parent / "lib"):
            for name in _NGSPICE_LIBRARIES:
                if (folder / name).is_file():
                    return str(folder / name)
        return None

    def version(self, key: str) -> str:
        """The first line the tool prints for its version, or ``unknown``."""
        if key in MODULES and key not in self._versions:
            try:
                self.command(key)
                self._versions[key] = f"{key} {importlib.metadata.version(MODULES[key][1])}"
            except (ToolMissing, importlib.metadata.PackageNotFoundError):
                self._versions[key] = "unknown"
        if key == "ngspice" and key not in self._versions and self.available(key):
            found = self.command(key)
            if len(found) == 1 and is_library(found[0]):
                # A library prints no version without being loaded: name the file.
                self._versions[key] = f"shared library {Path(found[0]).name}"
        if key not in self._versions:
            spec = TOOLS[key]
            try:
                proc = run_process(
                    [*self.command(key), *spec.version_args], env=child_env(), timeout=60
                )
                lines = [ln.strip() for ln in proc.output.splitlines() if ln.strip()]
                self._versions[key] = lines[0] if lines else "unknown"
            except (ToolMissing, OSError):
                self._versions[key] = "unknown"
        return self._versions[key]

    def describe(self) -> dict[str, str]:
        """``{tool: version or 'missing'}`` for the report header."""
        report = {}
        for key in (*TOOLS, *MODULES):
            report[key] = self.version(key) if self.available(key) else "missing"
        return report


def _importable(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False
