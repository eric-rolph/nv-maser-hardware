"""firmware: PlatformIO projects build, fit their limits and pass host tests.

For every ``firmware/*/platformio.ini``:

``limits``
    The project's ``hwcheck.yaml`` declares a flash and a RAM limit for every
    environment that targets a device.
``build:<env>``
    ``pio run -e <env>`` succeeds from a clean workspace.
``size:<env>``
    The flash and RAM use that PlatformIO reports stays within the limits.
``native-tests``
    The project has host unit tests (a ``test`` folder and a ``native``
    environment) and ``pio test -e native`` passes. PlatformIO compiles them
    with ``gcc`` and ``g++``; where these are missing the case reports a
    missing tool, as it does for a missing PlatformIO.

Builds use a workspace in the scratch folder, so nothing is written into
the repository. PlatformIO itself resolves and downloads platforms and
libraries; that is the one place where a check reaches the network.
"""

from __future__ import annotations

import configparser
import dataclasses
import functools
import hashlib
import re
import shutil
from pathlib import Path

from . import folderconfig
from .core import (
    Case,
    CaseResult,
    CheckFailed,
    Context,
    ToolMissing,
    child_env,
    iter_files,
    rel,
    run_process,
)

AREA = "firmware"
PROJECT_GLOB = "firmware/*/platformio.ini"
BUILD_TIMEOUT_S = 1800.0
TEST_TIMEOUT_S = 900.0
_SIZE_LINE = re.compile(
    r"^(RAM|Flash):\s+\[[^\]]*\]\s+[\d.]+% \(used (\d+) bytes from (\d+) bytes\)", re.MULTILINE
)
_TEST_SUMMARY = re.compile(
    r"(\d+) test cases?: (?:(\d+) failed, )?(?:(\d+) skipped, )?(\d+) succeeded"
)


def projects(root: Path) -> list[Path]:
    """The firmware project folders."""
    return [ini.parent for ini in iter_files(root, PROJECT_GLOB)]


@dataclasses.dataclass(frozen=True)
class Environment:
    name: str
    platform: str

    @property
    def native(self) -> bool:
        return self.platform.strip().lower() == "native"


def environments(project: Path) -> list[Environment]:
    """The ``[env:NAME]`` sections of the project's platformio.ini."""
    parser = configparser.ConfigParser(
        interpolation=None, inline_comment_prefixes=(";", "#"), strict=False
    )
    try:
        parser.read_string((project / "platformio.ini").read_text(encoding="utf-8"))
    except configparser.Error as exc:
        raise CheckFailed(f"platformio.ini cannot be parsed: {exc}") from exc
    shared = parser["env"].get("platform", "") if parser.has_section("env") else ""
    found = []
    for section in parser.sections():
        if section.startswith("env:"):
            found.append(
                Environment(
                    name=section[4:].strip(), platform=parser[section].get("platform", shared)
                )
            )
    return found


def _env_names(project: Path) -> list[Environment]:
    try:
        return environments(project)
    except CheckFailed:
        return []


def declared_limits(project: Path) -> dict[str, dict[str, int]]:
    """``{environment: {"flash_bytes": n, "ram_bytes": n}}`` from hwcheck.yaml."""
    config = folderconfig.load(project)
    limits = config.get("limits")
    if not isinstance(limits, dict) or not limits:
        raise CheckFailed(
            f"{folderconfig.FILENAME} must declare 'limits' with flash_bytes and "
            "ram_bytes for each environment"
        )
    checked: dict[str, dict[str, int]] = {}
    for env, entry in limits.items():
        ok = isinstance(entry, dict) and all(
            isinstance(entry.get(key), int)
            and not isinstance(entry.get(key), bool)
            and entry[key] > 0
            for key in ("flash_bytes", "ram_bytes")
        )
        if not ok:
            raise CheckFailed(
                f"{folderconfig.FILENAME}: limits.{env} needs whole numbers "
                "'flash_bytes' and 'ram_bytes'"
            )
        checked[str(env)] = {"flash_bytes": entry["flash_bytes"], "ram_bytes": entry["ram_bytes"]}
    return checked


@dataclasses.dataclass
class BuildResult:
    seconds: float
    sizes: dict[str, tuple[int, int]]  # "flash"/"ram" -> (used, available)


def parse_sizes(output: str) -> dict[str, tuple[int, int]]:
    """Flash and RAM use from the size summary that ``pio run`` prints."""
    sizes = {}
    for label, used, total in _SIZE_LINE.findall(output):
        sizes[label.lower()] = (int(used), int(total))
    return sizes


def _pio_env(workspace: Path) -> dict[str, str]:
    return child_env(
        {
            "PYTHONUTF8": "1",
            "PLATFORMIO_WORKSPACE_DIR": str(workspace),
            "PLATFORMIO_SETTING_ENABLE_TELEMETRY": "No",
        }
    )


def _workspace(ctx: Context, project: Path, label: str) -> Path:
    """A fresh build workspace with a short name.

    PlatformIO nests object files deeply below it, and Windows limits a
    path to 260 characters unless long paths are switched on.
    """
    digest = hashlib.sha1(f"{ctx.rel(project)}:{label}".encode()).hexdigest()[:8]
    return ctx.scratch("pio", digest)


def build(ctx: Context, project: Path, env: str) -> BuildResult:
    """Build one environment from a clean workspace (once per context)."""
    return ctx.memo(("build", project, env), lambda: _build(ctx, project, env))


def _build(ctx: Context, project: Path, env: str) -> BuildResult:
    command = ctx.tools.command("pio")
    workspace = _workspace(ctx, project, env)
    proc = run_process(
        [*command, "run", "-d", str(project), "-e", env, "-j", str(ctx.jobs)],
        env=_pio_env(workspace),
        timeout=BUILD_TIMEOUT_S,
    )
    if proc.timed_out:
        raise CheckFailed(f"pio run did not finish within {BUILD_TIMEOUT_S:.0f} s")
    if proc.returncode != 0:
        raise CheckFailed(
            f"pio run -e {env} failed with exit code {proc.returncode}:\n" + ctx.clean(proc.tail())
        )
    return BuildResult(seconds=proc.seconds, sizes=parse_sizes(proc.output))


def check_limits(ctx: Context, project: Path) -> CaseResult:
    targets = [e.name for e in environments(project) if not e.native]
    if not targets and "limits" not in folderconfig.load(project):
        return CaseResult("no environment targets a device")
    limits = declared_limits(project)
    missing = [name for name in targets if name not in limits]
    if missing:
        raise CheckFailed(
            f"{folderconfig.FILENAME} declares no limits for the environment(s): {', '.join(missing)}"
        )
    unknown = sorted(set(limits) - set(targets))
    if unknown:
        raise CheckFailed(
            f"{folderconfig.FILENAME} declares limits for environment(s) that "
            f"platformio.ini does not have: {', '.join(unknown)}"
        )
    return CaseResult(
        "; ".join(
            f"{name}: flash {limits[name]['flash_bytes']} B, RAM {limits[name]['ram_bytes']} B"
            for name in targets
        )
    )


def check_build(ctx: Context, project: Path, env: str) -> CaseResult:
    result = build(ctx, project, env)
    return CaseResult(
        f"built in {result.seconds:.0f} s by {ctx.tools.version('pio')}",
        data={"sizes": result.sizes},
    )


def check_size(ctx: Context, project: Path, env: str) -> CaseResult:
    result = build(ctx, project, env)
    limit = declared_limits(project).get(env)
    if limit is None:
        raise CheckFailed(f"{folderconfig.FILENAME} declares no limits for the environment {env}")
    problems, report = [], []
    for label, key in (("flash", "flash_bytes"), ("ram", "ram_bytes")):
        if label not in result.sizes:
            problems.append(f"PlatformIO printed no {label} use for this environment")
            continue
        used, available = result.sizes[label]
        report.append(f"{label} {used} of {limit[key]} B allowed ({available} B on the device)")
        if limit[key] > available:
            problems.append(
                f"the {label} limit of {limit[key]} B is larger than the device ({available} B)"
            )
        if used > limit[key]:
            problems.append(f"{label} use {used} B exceeds the limit of {limit[key]} B")
    if problems:
        raise CheckFailed("\n".join(problems), data={"sizes": result.sizes})
    return CaseResult("; ".join(report), data={"sizes": result.sizes})


def _missing_host_compilers() -> list[str]:
    """The compilers that ``pio test -e native`` would start and not find.

    PlatformIO's native platform builds with the GNU tools of SCons: C with
    ``gcc`` (or with ``cc`` where there is no ``gcc``) and C++ with ``g++``.
    It uses no other compiler, so a clang on ``PATH`` does not help.
    """
    missing = []
    if not (shutil.which("gcc") or shutil.which("cc")):
        missing.append("gcc")
    if not shutil.which("g++"):
        missing.append("g++")
    return missing


def check_native_tests(ctx: Context, project: Path) -> CaseResult:
    waiver = folderconfig.load(project).get("native_tests")
    if (
        isinstance(waiver, dict)
        and isinstance(waiver.get("waived"), str)
        and waiver["waived"].strip()
    ):
        return CaseResult(f"waived: {waiver['waived'].strip()}")
    test_dir = project / "test"
    has_tests = test_dir.is_dir() and any(p.is_file() for p in test_dir.rglob("*"))
    native = [e.name for e in environments(project) if e.native]
    if not has_tests:
        raise CheckFailed(
            "no host unit tests: the project has no test folder, so nothing checks "
            "its logic without the hardware"
        )
    if "native" not in native:
        raise CheckFailed("the project has a test folder, but platformio.ini has no [env:native]")
    command = ctx.tools.command("pio")
    missing = _missing_host_compilers()
    if missing:
        raise ToolMissing(
            f"host compiler{'s' if len(missing) > 1 else ''} {' and '.join(missing)}",
            "pio test -e native compiles for this machine with gcc and g++ and with no "
            "other compiler: put both on PATH (on Windows, install MinGW-w64)",
        )
    workspace = _workspace(ctx, project, "native-tests")
    proc = run_process(
        [*command, "test", "-d", str(project), "-e", "native"],
        env=_pio_env(workspace),
        timeout=TEST_TIMEOUT_S,
    )
    if proc.timed_out:
        raise CheckFailed(f"pio test did not finish within {TEST_TIMEOUT_S:.0f} s")
    if proc.returncode != 0:
        raise CheckFailed(
            f"pio test -e native failed with exit code {proc.returncode}:\n"
            + ctx.clean(proc.tail(25))
        )
    summary = _TEST_SUMMARY.search(proc.output)
    return CaseResult(summary.group(0) if summary else "pio test -e native passed")


def check_inventory(ctx: Context) -> CaseResult:
    found = {}
    for project in projects(ctx.root):
        found[ctx.rel(project)] = [e.name for e in _env_names(project)]
    text = ", ".join(
        f"{name} ({', '.join(envs) or 'no environments'})" for name, envs in found.items()
    )
    return CaseResult(f"{len(found)} projects: {text}" if found else "0 projects", data=found)


def collect(root: Path) -> list[Case]:
    cases = [Case(AREA, "firmware::inventory", check_inventory)]
    for project in projects(root):
        ident = rel(root, project)
        cases.append(
            Case(AREA, f"{ident}::limits", functools.partial(check_limits, project=project))
        )
        for env in _env_names(project):
            if env.native:
                continue
            cases.append(
                Case(
                    AREA,
                    f"{ident}::build:{env.name}",
                    functools.partial(check_build, project=project, env=env.name),
                    tools=("pio",),
                )
            )
            cases.append(
                Case(
                    AREA,
                    f"{ident}::size:{env.name}",
                    functools.partial(check_size, project=project, env=env.name),
                    tools=("pio",),
                )
            )
        cases.append(
            Case(
                AREA,
                f"{ident}::native-tests",
                functools.partial(check_native_tests, project=project),
                tools=("pio",),
            )
        )
    return cases
