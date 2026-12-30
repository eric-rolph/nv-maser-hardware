"""Finding the external programs through their environment variables and PATH."""

import ctypes.util
import os
import sys

import pytest

from hwcheck.core import ToolMissing, run_process
from hwcheck.tools import TOOLS, ToolLocator


@pytest.fixture
def no_tools(monkeypatch, tmp_path):
    """An environment with no tool variable, an empty PATH and no library the system knows."""
    for spec in TOOLS.values():
        monkeypatch.delenv(spec.env_var, raising=False)
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setattr(ctypes.util, "find_library", lambda name: None)
    return empty


def fake_program(folder, name: str):
    """An executable file called ``name`` (with the platform's suffix)."""
    path = folder / (name + (".cmd" if os.name == "nt" else ""))
    path.write_text(
        "@echo off\r\necho fake 1.2.3\r\n" if os.name == "nt" else "#!/bin/sh\necho fake 1.2.3\n"
    )
    path.chmod(0o755)
    return path


@pytest.mark.parametrize("key", sorted(TOOLS))
def test_a_missing_tool_says_how_to_provide_it(no_tools, key):
    with pytest.raises(ToolMissing) as failure:
        ToolLocator().command(key)
    assert f"set the environment variable {TOOLS[key].env_var}" in str(failure.value)
    assert not ToolLocator().available(key)


@pytest.mark.parametrize("key", sorted(TOOLS))
def test_the_environment_variable_names_the_program(no_tools, monkeypatch, tmp_path, key):
    program = fake_program(tmp_path, "my-" + key)
    monkeypatch.setenv(TOOLS[key].env_var, str(program))
    assert ToolLocator().command(key) == [str(program)]


@pytest.mark.parametrize("key", sorted(TOOLS))
def test_without_the_variable_the_program_is_taken_from_path(no_tools, key):
    program = fake_program(no_tools, TOOLS[key].names[0])
    found = ToolLocator().command(key)
    assert len(found) == 1 and os.path.samefile(found[0], program)
    assert ToolLocator().version(key) == "fake 1.2.3"


def test_a_variable_that_names_no_program_is_an_error_not_a_fallback(
    no_tools, monkeypatch, tmp_path
):
    fake_program(no_tools, "openscad")  # on PATH, but the variable points elsewhere
    monkeypatch.setenv("OPENSCAD", str(tmp_path / "no-such-openscad"))
    with pytest.raises(
        ToolMissing, match="OPENSCAD is set, but it does not name an existing program"
    ):
        ToolLocator().command("openscad")


def test_an_override_replaces_or_removes_a_tool(no_tools):
    locator = ToolLocator({"pio": [sys.executable, "stub.py"], "openscad": None})
    assert locator.command("pio") == [sys.executable, "stub.py"]
    with pytest.raises(ToolMissing):
        locator.command("openscad")
    assert locator.describe()["openscad"] == "missing"


def test_a_process_over_its_time_limit_is_stopped_with_its_children(tmp_path):
    marker = tmp_path / "child-finished"
    child = f"import time, pathlib; time.sleep(4); pathlib.Path({str(marker)!r}).write_text('late')"
    parent = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(30)"
    result = run_process([sys.executable, "-c", parent], timeout=1.5)
    assert result.timed_out and result.returncode is None
    # Stopped, not waited for: the parent would sleep 30 s. No tighter, because a busy
    # machine may take many seconds to start and to stop two processes.
    assert result.seconds < 28
    import time

    time.sleep(4.5)
    assert not marker.exists(), "the child of the timed-out process kept running"


def test_output_is_captured_as_text_with_plain_newlines():
    result = run_process(
        [sys.executable, "-c", "import sys; print('one'); print('two', file=sys.stderr)"]
    )
    assert (result.returncode, result.stdout, result.stderr, result.timed_out) == (
        0,
        "one\n",
        "two\n",
        False,
    )
    assert result.tail(1) == "two"
