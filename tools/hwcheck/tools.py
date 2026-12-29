"""Finding the external programs: OpenSCAD, kicad-cli and PlatformIO.

Each program is looked up first through its environment variable and then
on ``PATH``. Nothing else is searched, so a run says exactly which program it
used and no machine-specific path lives in this repository.
"""

from __future__ import annotations

import dataclasses
import os
import shutil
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
}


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
        spec = TOOLS[key]
        if key in self._overrides:
            override = self._overrides[key]
            if override is None:
                return ToolMissing(key, "disabled for this run")
            return list(override)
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
        for name in spec.names:
            on_path = shutil.which(name)
            if on_path:
                return [on_path]
        return ToolMissing(
            key,
            f"set the environment variable {spec.env_var} to the program, or put "
            f"{' or '.join(spec.names)} on PATH ({spec.purpose})",
        )

    def version(self, key: str) -> str:
        """The first line the tool prints for its version, or ``unknown``."""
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
        for key in TOOLS:
            report[key] = self.version(key) if self.available(key) else "missing"
        return report
