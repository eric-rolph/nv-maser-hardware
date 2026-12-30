"""Running generator scripts into a scratch folder and reading what they wrote.

Two ways of running a generator are supported:

``--out-dir``
    A generator whose source mentions ``--out-dir`` is run where it stands
    and told to write into an empty scratch folder.

copy
    Any other generator writes beside itself or into the current directory.
    Its folder is copied to a scratch folder and the copy is run there, so
    the repository is never written to.
"""

from __future__ import annotations

import ast
import dataclasses
import json
import os
import re
import shutil
from pathlib import Path

from .core import CheckFailed, Context, ProcResult, child_env, python_exe, run_process

GENERATOR_TIMEOUT_S = 300.0
_COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    ".pio",
    "stl",
    "drawings",
    "gerbers",
    "*.stl",
    "*.step",
    "*.stp",
    "*.pdf",
    "*.png",
)
_WAIVER = re.compile(r"^#\s*hwcheck:\s*no-spec\s*[-:]+\s*(\S.*)$", re.MULTILINE)


@dataclasses.dataclass(frozen=True)
class WrittenFile:
    """One file a generator wrote, with how it was opened where known."""

    relpath: str
    data: bytes
    text_mode: bool | None  # None: not seen being opened (written some other way)
    newline: str | None
    encoding: str | None

    @property
    def platform_newlines(self) -> bool:
        """Opened as text without ``newline=``: CRLF on Windows, LF elsewhere."""
        return self.text_mode is True and self.newline is None

    @property
    def platform_encoding(self) -> bool:
        """Opened as text without ``encoding=``: the locale decides the bytes.

        So does ``encoding="locale"``, which asks for the same thing by name.
        """
        return self.text_mode is True and self.encoding in (None, "locale")

    def posix_bytes(self) -> bytes:
        """The bytes this file has when the generator runs on Linux or macOS."""
        if self.platform_newlines and os.linesep == "\r\n":
            return self.data.replace(b"\r\n", b"\n")
        return self.data

    def windows_bytes(self) -> bytes:
        """The bytes this file has when the generator runs on Windows."""
        if self.platform_newlines and os.linesep != "\r\n":
            return self.data.replace(b"\n", b"\r\n")
        return self.data


@dataclasses.dataclass
class GeneratorRun:
    script: Path
    mode: str
    outdir: Path
    proc: ProcResult
    files: dict[str, WrittenFile]

    def require_success(self, ctx: Context) -> None:
        if self.proc.timed_out:
            raise CheckFailed(f"the generator did not finish within {GENERATOR_TIMEOUT_S:.0f} s")
        if self.proc.returncode != 0:
            raise CheckFailed(
                f"the generator exited with code {self.proc.returncode}:\n"
                + ctx.clean(self.proc.tail())
            )

    def outputs(self, suffixes: tuple[str, ...]) -> list[WrittenFile]:
        return [f for name, f in sorted(self.files.items()) if name.lower().endswith(suffixes)]


def accepts_out_dir(script: Path) -> bool:
    return "--out-dir" in script.read_text(encoding="utf-8")


def _snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    seen = {}
    for path in folder.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            stat = path.stat()
            seen[path.relative_to(folder).as_posix()] = (stat.st_mtime_ns, stat.st_size)
    return seen


def run_generator(ctx: Context, script: Path) -> GeneratorRun:
    """Run ``script`` once per context and return what it wrote."""
    return ctx.memo(("generator", script), lambda: _run_generator(ctx, script))


def _run_generator(ctx: Context, script: Path) -> GeneratorRun:
    slug = ctx.rel(script).replace("/", "__")
    record = ctx.scratch("gen", slug + ".rec") / "opens.json"
    env = child_env(
        {
            "HWCHECK_GENRUN_RECORD": str(record),
            # spec.load() in the generator reads the repository under test.
            "HWCHECK_ROOT": str(ctx.root),
            # One mode for every caller and platform: what the generator reads
            # and writes as text is UTF-8, whether or not it says so. genrun
            # notes where it does not, and ::byte-identical reports that.
            "PYTHONUTF8": "1",
        }
    )
    if accepts_out_dir(script):
        mode = "--out-dir"
        outdir = ctx.scratch("gen", slug)
        before: dict[str, tuple[int, int]] = {}
        argv = [python_exe(), "-m", "hwcheck.genrun", str(script), "--out-dir", str(outdir)]
    else:
        mode = "copy"
        outdir = ctx.workdir / "gen" / slug
        if outdir.exists():
            shutil.rmtree(outdir)
        shutil.copytree(script.parent, outdir, ignore=_COPY_IGNORE)
        before = _snapshot(outdir)
        argv = [python_exe(), "-m", "hwcheck.genrun", str(outdir / script.name)]
    proc = run_process(argv, cwd=outdir, env=env, timeout=GENERATOR_TIMEOUT_S)

    opened: dict[str, dict] = {}
    if record.is_file():
        for entry in json.loads(record.read_text(encoding="utf-8")):
            try:
                name = Path(entry["path"]).resolve().relative_to(outdir).as_posix()
            except ValueError:
                continue  # written somewhere else, e.g. a log in the temp folder
            opened[name] = entry  # the last open of a file decides its bytes

    files: dict[str, WrittenFile] = {}
    for name, stamp in sorted(_snapshot(outdir).items()):
        if name not in opened and before.get(name) == stamp:
            continue  # copied in and left alone: not an output
        note = opened.get(name)
        files[name] = WrittenFile(
            relpath=name,
            data=(outdir / name).read_bytes(),
            text_mode=None if note is None else not note["binary"],
            newline=None if note is None else note["newline"],
            encoding=None if note is None else note["encoding"],
        )
    return GeneratorRun(script=script, mode=mode, outdir=outdir, proc=proc, files=files)


def spec_source(script: Path) -> str:
    """Check that a generator takes its numbers from ``hwcheck.spec``.

    Passes when the script imports ``hwcheck.spec`` or carries the comment
    ``# hwcheck: no-spec -- <reason>``. This shows that the generator is
    wired to the design basis; it cannot show that every number comes from it.
    """
    source = script.read_text(encoding="utf-8")
    waiver = _WAIVER.search(source)
    if waiver:
        return f"waived: {waiver.group(1).strip()}"
    tree = ast.parse(source, filename=script.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(
                a.name == "hwcheck.spec" or a.name.startswith("hwcheck.spec.") for a in node.names
            ):
                return "imports hwcheck.spec"
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "hwcheck.spec" or module.startswith("hwcheck.spec."):
                return "imports hwcheck.spec"
            if module == "hwcheck" and any(a.name == "spec" for a in node.names):
                return "imports hwcheck.spec"
    raise CheckFailed(
        "does not import hwcheck.spec: its dimensions and values are typed into "
        "the script, not read from spec/design_basis.yaml"
    )
