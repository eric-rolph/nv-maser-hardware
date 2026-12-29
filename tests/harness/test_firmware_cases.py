"""firmware cases, with a stand-in for PlatformIO.

The stand-in prints what the real ``pio`` printed for the shimming controller
(captured from a build of this repository's firmware with its unresolvable
library line removed), so the size parsing is tested against real output.
"""

import json
from pathlib import Path

import pytest

from hwcheck import firmware, runner
from hwcheck.core import CheckFailed, Context, ToolMissing, default_jobs
from hwcheck.tools import ToolLocator

PLATFORMIO_INI = """
    ; shared settings
    [env]
    platform = ststm32
    framework = arduino

    [env:dev]
    board = nucleo_h743zi  ; evaluation board

    [env:native]
    platform = native
"""

LIMITS = """
    limits:
      dev:
        flash_bytes: 1048576
        ram_bytes: 262144
"""

REAL_SIZE_OUTPUT = """\
Processing stm32h743vit6 (platform: ststm32; board: nucleo_h743zi; framework: arduino)
Linking .pio/build/stm32h743vit6/firmware.elf
Checking size .pio/build/stm32h743vit6/firmware.elf
Advanced Memory Usage is available via "PlatformIO Home > Project Inspect"
RAM:   [          ]   0.4% (used 2092 bytes from 524288 bytes)
Flash: [          ]   2.1% (used 43524 bytes from 2097152 bytes)
========================= [SUCCESS] Took 20.73 seconds =========================
"""

# Stand-in for pio: behaves as the word in <project>/stub.txt says.
STUB_PIO = """
    import json
    import os
    import sys
    from pathlib import Path

    args = sys.argv[1:]
    project = Path(args[args.index("-d") + 1])
    mode = (project / "stub.txt").read_text().strip() if (project / "stub.txt").exists() else "ok"
    with open(os.environ["STUB_PIO_LOG"], "a") as log:
        log.write(json.dumps({"args": args, "workspace": os.environ.get("PLATFORMIO_WORKSPACE_DIR")}) + "\\n")
    if args[0] == "test":
        if mode == "tests-fail":
            print("test/test_core/test_main.cpp:12: test_scale: Expected 1 Was 2 [FAILED]")
            print("=== 3 test cases: 1 failed, 2 succeeded in 00:00:01.2 ===")
            sys.exit(1)
        print("=== 3 test cases: 3 succeeded in 00:00:01.2 ===")
        sys.exit(0)
    if mode == "nolib":
        print("Library Manager: Installing example/No Such Library @ ^1.0.3")
        print("UnknownPackageError: Could not find the package with 'example/No Such Library @ ^1.0.3' requirements")
        sys.exit(1)
    print("Processing dev (platform: ststm32; board: nucleo_h743zi; framework: arduino)")
    if mode != "nosize":
        print("RAM:   [          ]   0.4% (used 2092 bytes from 524288 bytes)")
        print("Flash: [          ]   2.1% (used 43524 bytes from 2097152 bytes)")
    print("========================= [SUCCESS] Took 20.73 seconds =========================")
"""


@pytest.fixture
def project(make_repo, context, stub_tool, tmp_path, monkeypatch):
    """``project(mode, limits=...)`` -> (root, ctx, cases by name, log reader)."""
    log = tmp_path / "pio.log"
    monkeypatch.setenv("STUB_PIO_LOG", str(log))

    def make(
        mode: str = "ok", limits: str | None = LIMITS, extra: dict | None = None, pio: bool = True
    ):
        files = {
            "firmware/ctrl/platformio.ini": PLATFORMIO_INI,
            "firmware/ctrl/stub.txt": mode + "\n",
        }
        if limits is not None:
            files["firmware/ctrl/hwcheck.yaml"] = limits
        files.update(extra or {})
        root = make_repo(files)
        ctx = context(root, pio=stub_tool("pio", STUB_PIO)) if pio else context(root)
        cases = {
            c.id.split("::", 1)[1]: c
            for c in firmware.collect(root)
            if c.id.startswith("firmware/")
        }

        def calls():
            return (
                [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            )

        return root, ctx, cases, calls

    return make


def test_environments_are_read_from_platformio_ini(make_repo):
    root = make_repo({"firmware/ctrl/platformio.ini": PLATFORMIO_INI})
    envs = firmware.environments(root / "firmware/ctrl")
    assert [(e.name, e.platform, e.native) for e in envs] == [
        ("dev", "ststm32", False),
        ("native", "native", True),
    ]


def test_the_size_summary_of_a_real_build_is_parsed():
    assert firmware.parse_sizes(REAL_SIZE_OUTPUT) == {
        "ram": (2092, 524288),
        "flash": (43524, 2097152),
    }
    assert firmware.parse_sizes("no summary here") == {}


def test_a_project_gets_build_and_size_cases_for_device_environments_only(project):
    _, _, cases, _ = project()
    assert sorted(cases) == ["build:dev", "limits", "native-tests", "size:dev"]


def test_a_successful_build_within_its_limits_passes_and_builds_once(project):
    root, ctx, cases, calls = project()
    assert cases["limits"].execute(ctx).detail == "dev: flash 1048576 B, RAM 262144 B"
    assert cases["build:dev"].execute(ctx).data == {
        "sizes": {"ram": (2092, 524288), "flash": (43524, 2097152)}
    }
    assert cases["size:dev"].execute(ctx).detail == (
        "flash 43524 of 1048576 B allowed (2097152 B on the device); "
        "ram 2092 of 262144 B allowed (524288 B on the device)"
    )
    made = calls()
    assert len(made) == 1, "build and size share one build"
    assert made[0]["args"][:1] == ["run"] and made[0]["args"][-4:] == ["-e", "dev", "-j", "2"]
    # The build workspace is in the scratch folder, not in the repository.
    assert str(root) not in made[0]["workspace"]
    assert not (root / "firmware/ctrl/.pio").exists()


def test_build_workspaces_have_short_names_whatever_project_and_environment_are_called(project):
    """PlatformIO nests object files deeply below it, and Windows stops at 260 characters."""
    two_boards = (
        "[env]\nplatform = ststm32\n\n"
        "[env:nucleo_h743zi_release_build]\nboard = nucleo_h743zi\n\n"
        "[env:nucleo_h743zi_debug_build]\nboard = nucleo_h743zi\n"
    )
    limits = (
        "limits:\n"
        "  nucleo_h743zi_release_build:\n    flash_bytes: 1048576\n    ram_bytes: 262144\n"
        "  nucleo_h743zi_debug_build:\n    flash_bytes: 1048576\n    ram_bytes: 262144\n"
    )
    _, ctx, cases, calls = project(
        limits=limits, extra={"firmware/ctrl/platformio.ini": two_boards}
    )
    cases["build:nucleo_h743zi_release_build"].execute(ctx)
    cases["build:nucleo_h743zi_debug_build"].execute(ctx)
    workspaces = [Path(call["workspace"]) for call in calls()]
    assert len(set(workspaces)) == 2, "each environment builds in a workspace of its own"
    for workspace in workspaces:
        assert workspace.parent == ctx.workdir / "pio"
        assert len(workspace.name) <= 8, "a short tag, not the names of project and environment"


def test_a_build_never_gets_more_than_four_jobs(project, stub_tool, monkeypatch):
    """The machine is shared: HWCHECK_JOBS may lower the number of jobs, not raise it."""
    for wanted, given in (("16", 4), ("4", 4), ("3", 3), ("1", 1), ("0", 1), ("many", 1)):
        monkeypatch.setenv("HWCHECK_JOBS", wanted)
        assert default_jobs() == given
    monkeypatch.delenv("HWCHECK_JOBS")
    assert 1 <= default_jobs() <= 4

    monkeypatch.setenv("HWCHECK_JOBS", "16")
    root, _, cases, calls = project()
    locator = ToolLocator({"pio": stub_tool("pio", STUB_PIO), "openscad": None, "kicad-cli": None})
    with Context(root, tools=locator) as ctx:
        cases["build:dev"].execute(ctx)
    assert calls()[0]["args"][-2:] == ["-j", "4"]


@pytest.mark.parametrize(
    ("limits", "problem"),
    [
        (
            "limits:\n  dev:\n    flash_bytes: 40000\n    ram_bytes: 262144\n",
            "flash use 43524 B exceeds the limit of 40000 B",
        ),
        (
            "limits:\n  dev:\n    flash_bytes: 1048576\n    ram_bytes: 2000\n",
            "ram use 2092 B exceeds the limit of 2000 B",
        ),
        (
            "limits:\n  dev:\n    flash_bytes: 4194304\n    ram_bytes: 262144\n",
            "the flash limit of 4194304 B is larger than the device",
        ),
    ],
)
def test_a_build_outside_its_limits_fails_the_size_case(project, limits, problem):
    _, ctx, cases, _ = project(limits=limits)
    cases["build:dev"].execute(ctx)
    with pytest.raises(CheckFailed, match=problem):
        cases["size:dev"].execute(ctx)


def test_a_failed_build_fails_build_and_size_with_the_tool_output(project):
    _, ctx, cases, calls = project("nolib")
    for name in ("build:dev", "size:dev"):
        with pytest.raises(CheckFailed) as failure:
            cases[name].execute(ctx)
        assert "pio run -e dev failed with exit code 1" in str(failure.value)
        assert (
            "UnknownPackageError: Could not find the package with 'example/No Such Library"
            in str(failure.value)
        )
    assert len(calls()) == 1


def test_a_build_without_a_size_summary_fails_the_size_case(project):
    _, ctx, cases, _ = project("nosize")
    with pytest.raises(CheckFailed, match="PlatformIO printed no flash use"):
        cases["size:dev"].execute(ctx)


@pytest.mark.parametrize(
    ("limits", "problem"),
    [
        (None, "hwcheck.yaml must declare 'limits'"),
        (
            "limits:\n  other:\n    flash_bytes: 1\n    ram_bytes: 1\n",
            "declares no limits for the environment\\(s\\): dev",
        ),
        (
            LIMITS + "      old:\n        flash_bytes: 1\n        ram_bytes: 1\n",
            "platformio.ini does not have: old",
        ),
        (
            "limits:\n  dev:\n    flash_bytes: lots\n    ram_bytes: 1\n",
            "limits.dev needs whole numbers",
        ),
    ],
)
def test_limits_must_be_declared_for_exactly_the_device_environments(project, limits, problem):
    _, ctx, cases, _ = project(limits=limits)
    with pytest.raises(CheckFailed, match=problem):
        cases["limits"].execute(ctx)


def test_a_project_with_only_a_native_environment_needs_no_limits(project):
    host_only = {"firmware/ctrl/platformio.ini": "[env:native]\nplatform = native\n"}
    _, ctx, cases, _ = project(limits=None, extra=host_only)
    assert sorted(cases) == ["limits", "native-tests"]
    assert cases["limits"].execute(ctx).detail == "no environment targets a device"


def test_a_project_without_host_tests_fails_unless_waived_with_a_reason(project):
    _, ctx, cases, _ = project()
    with pytest.raises(CheckFailed, match="no host unit tests"):
        cases["native-tests"].execute(ctx)
    _, ctx, cases, _ = project(
        limits=LIMITS + "    native_tests:\n      waived: bootloader stub with no logic\n"
    )
    assert cases["native-tests"].execute(ctx).detail == "waived: bootloader stub with no logic"


def test_host_tests_run_through_pio_test(project, monkeypatch):
    monkeypatch.setattr(firmware, "_missing_host_compilers", lambda: [])
    tests = {"firmware/ctrl/test/test_core/test_main.cpp": "int main() { return 0; }\n"}
    _, ctx, cases, calls = project(extra=tests)
    assert cases["native-tests"].execute(ctx).detail == "3 test cases: 3 succeeded"
    assert calls()[0]["args"][:1] == ["test"] and calls()[0]["args"][-2:] == ["-e", "native"]
    _, ctx, cases, _ = project("tests-fail", extra=tests)
    with pytest.raises(
        CheckFailed, match="(?s)pio test -e native failed with exit code 1.*test_scale"
    ):
        cases["native-tests"].execute(ctx)


def test_host_tests_need_a_native_environment(project):
    tests = {"firmware/ctrl/test/test_core/test_main.cpp": "int main() { return 0; }\n"}
    no_native = {**tests, "firmware/ctrl/platformio.ini": "[env:dev]\nplatform = ststm32\n"}
    _, ctx, cases, _ = project(extra=no_native)
    with pytest.raises(CheckFailed, match="has no \\[env:native\\]"):
        cases["native-tests"].execute(ctx)


def test_host_tests_need_the_compilers_that_platformio_starts(project, only_on_path):
    """PlatformIO's native platform compiles with gcc and g++, and with nothing else."""
    tests = {"firmware/ctrl/test/test_core/test_main.cpp": "int main() { return 0; }\n"}
    _, ctx, cases, calls = project(extra=tests)

    only_on_path("clang", "clang++")  # another compiler is of no use to it
    with pytest.raises(ToolMissing, match="^host compilers gcc and g\\+\\+ not found: "):
        cases["native-tests"].execute(ctx)
    only_on_path("clang", "clang++", "gcc")
    with pytest.raises(ToolMissing, match="^host compiler g\\+\\+ not found: "):
        cases["native-tests"].execute(ctx)
    only_on_path("g++")
    with pytest.raises(ToolMissing, match="^host compiler gcc not found: "):
        cases["native-tests"].execute(ctx)
    assert calls() == [], "pio test must not start without its compilers"
    # A missing compiler is a missing tool: a skip, or a failure when tools are required.
    assert runner.evaluate(cases["native-tests"], ctx, {}).status == runner.SKIP

    for present in (("gcc", "g++"), ("cc", "g++")):  # SCons takes cc where there is no gcc
        only_on_path(*present)
        assert cases["native-tests"].execute(ctx).detail == "3 test cases: 3 succeeded"


def test_without_pio_the_build_cases_skip_or_fail_when_tools_are_required(project, context):
    root, ctx, cases, _ = project(pio=False)
    assert runner.evaluate(cases["build:dev"], ctx, {}).status == runner.SKIP
    assert runner.evaluate(cases["limits"], ctx, {}).status == runner.PASS
    strict = context(root, require_tools=True)
    assert runner.evaluate(cases["size:dev"], strict, {}).status == runner.FAIL
