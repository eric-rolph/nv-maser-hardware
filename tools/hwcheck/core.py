"""Shared pieces of hwcheck: cases, outcomes, the run context and processes.

A *case* is one named check on one artefact, for example
``cad/probe-housing/probe_housing.scad::bodies``. Every sub-command builds a
list of cases; the command line and the pytest gate run the same list.
"""

from __future__ import annotations

import dataclasses
import fnmatch
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

AREAS = ("cad", "pcb", "firmware", "bom", "spec", "hygiene")


class CheckFailed(AssertionError):
    """A check ran to completion and the artefact does not meet it.

    ``data`` carries the findings in machine-readable form where there are
    any (ERC violations, BOM lint rows and so on).
    """

    def __init__(self, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.data = data


class ToolMissing(Exception):
    """An external program that a check needs could not be found."""

    def __init__(self, tool: str, hint: str) -> None:
        super().__init__(f"{tool} not found: {hint}")
        self.tool = tool
        self.hint = hint


@dataclasses.dataclass(frozen=True)
class CaseResult:
    """What a passing case reports: one line of detail and optional data."""

    detail: str = ""
    data: Any = None


@dataclasses.dataclass(frozen=True)
class Case:
    """One check on one artefact.

    ``run`` returns a :class:`CaseResult` (or a plain string, or ``None``)
    when the check passes. It raises :class:`CheckFailed` when the artefact
    fails the check and :class:`ToolMissing` when the check could not be made.
    Any other exception is a fault in the harness or its configuration.
    """

    area: str
    id: str
    run: Callable[[Context], CaseResult | str | None] = dataclasses.field(compare=False)

    def execute(self, ctx: Context) -> CaseResult:
        result = self.run(ctx)
        if result is None:
            return CaseResult()
        if isinstance(result, str):
            return CaseResult(detail=result)
        return result


@dataclasses.dataclass
class ProcResult:
    argv: list[str]
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool
    seconds: float

    @property
    def output(self) -> str:
        return self.stdout + ("\n" if self.stdout and self.stderr else "") + self.stderr

    def tail(self, lines: int = 15) -> str:
        """The last lines of the combined output, for failure messages."""
        text = [ln for ln in self.output.splitlines() if ln.strip()]
        return "\n".join(text[-lines:])


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stop a process and everything it started."""
    try:
        if os.name == "nt":
            system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
            subprocess.run(
                [str(system / "taskkill.exe"), "/T", "/F", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass
    if proc.poll() is None:
        proc.kill()


def run_process(
    argv: Iterable[str | os.PathLike],
    *,
    cwd: str | os.PathLike | None = None,
    env: dict[str, str] | None = None,
    timeout: float | None = None,
) -> ProcResult:
    """Run a program, capture its output and stop its whole tree on timeout."""
    args = [os.fspath(a) for a in argv]
    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    start = time.monotonic()
    proc = subprocess.Popen(
        args,
        cwd=os.fspath(cwd) if cwd is not None else None,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **kwargs,
    )
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc)
        out, err = proc.communicate()
    return ProcResult(
        argv=args,
        returncode=None if timed_out else proc.returncode,
        stdout=out.decode("utf-8", errors="replace").replace("\r\n", "\n"),
        stderr=err.decode("utf-8", errors="replace").replace("\r\n", "\n"),
        timed_out=timed_out,
        seconds=time.monotonic() - start,
    )


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for a child process: ours, with UTF-8 standard streams."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra:
        env.update(extra)
    return env


def find_root(start: str | os.PathLike | None = None) -> Path:
    """Locate the repository root.

    Order: the ``HWCHECK_ROOT`` environment variable, the nearest parent of
    ``start`` (default: the current directory) that holds ``tools/hwcheck``,
    then the checkout this package was imported from.
    """
    env = os.environ.get("HWCHECK_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(start).resolve() if start is not None else Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / "tools" / "hwcheck" / "__init__.py").is_file():
            return folder
    return Path(__file__).resolve().parents[2]


def required_files(root: Path) -> tuple[str, ...]:
    """The rule files that the repository declares it cannot do without.

    ``pyproject.toml`` names them under ``[tool.hwcheck]`` as
    ``required_files``. The case of such a file exists whether or not the file
    does, and fails without it; a repository that declares none (a scratch
    repository of the self-tests) gets a case only for the files it has.
    """
    path = root / "pyproject.toml"
    if not path.is_file():
        return ()
    try:
        doc = tomllib.loads(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise CheckFailed(f"pyproject.toml cannot be read: {exc}") from exc
    tool = doc.get("tool")
    section = tool.get("hwcheck") if isinstance(tool, dict) else None
    names = section.get("required_files", []) if isinstance(section, dict) else []
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise CheckFailed("pyproject.toml: [tool.hwcheck] required_files must be a list of paths")
    return tuple(names)


def rel(root: Path, path: Path) -> str:
    """``path`` relative to ``root`` with forward slashes (stable on every OS)."""
    return path.resolve().relative_to(root.resolve()).as_posix()


class Context:
    """State shared by the cases of one run.

    Expensive work (a render, a generator run, a firmware build) is done once
    and remembered with :meth:`memo`, so that several cases can look at the
    same result. Scratch files live under :attr:`workdir`, outside the
    repository, and are removed by :meth:`close`.
    """

    def __init__(
        self,
        root: str | os.PathLike | None = None,
        *,
        require_tools: bool = False,
        tools: Any | None = None,
        jobs: int | None = None,
    ) -> None:
        from .tools import ToolLocator  # local import: tools imports this module

        self.root = Path(root).resolve() if root is not None else find_root()
        self.require_tools = require_tools
        self.tools = tools if tools is not None else ToolLocator()
        self.jobs = jobs if jobs is not None else default_jobs()
        self._memo: dict[Any, Any] = {}
        self._workdir: Path | None = None

    @property
    def workdir(self) -> Path:
        if self._workdir is None:
            self._workdir = Path(tempfile.mkdtemp(prefix="hwcheck-")).resolve()
        return self._workdir

    def scratch(self, *parts: str) -> Path:
        """A fresh, empty folder under the work directory."""
        folder = self.workdir.joinpath(*parts)
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        return folder

    def memo(self, key: Any, factory: Callable[[], Any]) -> Any:
        """Return the remembered value for ``key``, computing it once.

        An exception raised by ``factory`` is remembered too and raised again
        for every later caller, so a failed build is not repeated per case.
        """
        if key not in self._memo:
            try:
                self._memo[key] = (True, factory())
            except (CheckFailed, ToolMissing) as exc:
                self._memo[key] = (False, exc)
        ok, value = self._memo[key]
        if ok:
            return value
        raise value

    def rel(self, path: Path) -> str:
        return rel(self.root, path)

    def clean(self, text: str) -> str:
        """Replace machine-specific folders in tool output by placeholders.

        Failure messages then read the same on every machine and carry no
        user-profile path into logs or reports.
        """
        places = []
        if self._workdir is not None:
            places.append((str(self._workdir), "<scratch>"))
        places.append((str(self.root), "<repo>"))
        places.append((str(Path.home()), "~"))
        flags = re.IGNORECASE if os.name == "nt" else 0
        for raw, label in places:
            for variant in {raw, raw.replace("\\", "/"), raw.replace("\\", "\\\\")}:
                # re.sub rather than str.replace: Windows paths differ in case
                text = re.sub(re.escape(variant), label, text, flags=flags)
        return text

    def close(self) -> None:
        if self._workdir is not None:
            shutil.rmtree(self._workdir, ignore_errors=True)
            self._workdir = None

    def __enter__(self) -> Context:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def default_jobs() -> int:
    """Parallel build jobs: ``HWCHECK_JOBS`` or the core count, never above 4."""
    raw = os.environ.get("HWCHECK_JOBS", "")
    try:
        wanted = int(raw) if raw else (os.cpu_count() or 1)
    except ValueError:
        wanted = 1
    return max(1, min(4, wanted))


def python_exe() -> str:
    """The interpreter that runs hwcheck; generators run under the same one."""
    return sys.executable


def iter_files(root: Path, pattern: str) -> list[Path]:
    """Files under ``root`` matching a glob, sorted, skipping tool folders.

    The file name is matched with regard to case on every system.
    ``Path.glob`` alone ignores case on Windows, where ``PART.SCAD`` would
    then be a model and get its cases, and on Linux it would not.
    """
    skip = {".git", ".venv", "__pycache__", ".pio", ".pytest_cache", "node_modules"}
    name_pattern = pattern.rsplit("/", 1)[-1]
    listings: dict[Path, set[str]] = {}
    found = []
    for path in root.glob(pattern):
        if not path.is_file() or not fnmatch.fnmatchcase(path.name, name_pattern):
            continue
        # For a name without a wildcard, glob answers with the spelling of the
        # pattern: only the folder itself says how the file is really written.
        if path.parent not in listings:
            listings[path.parent] = set(os.listdir(path.parent))
        if path.name not in listings[path.parent]:
            continue
        parts = path.relative_to(root).parts
        if any(p in skip or p.endswith(".egg-info") for p in parts):
            continue
        found.append(path)
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())
