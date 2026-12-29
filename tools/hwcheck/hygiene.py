"""hygiene: text files are LF and UTF-8, and nothing personal is committed.

``gitattributes``
    ``.gitattributes`` pins LF for text and marks the binary file types.
``line-endings``
    No text file holds a carriage return.
``utf-8``
    Every text file is UTF-8 without a byte-order mark.
``user-profile-paths``
    No file names a folder inside somebody's user profile.
``e-mail-addresses``
    No file holds an e-mail address.

The files looked at are those git tracks plus new files it would add
(untracked and not ignored). Outside a git checkout the folder is walked
instead. A file is text unless ``.gitattributes`` marks its type as binary or
it contains a NUL byte. The patterns of ``.gitattributes`` are matched without
regard to case, on every system, so ``PART.STL`` is of the type ``*.stl``.

Text in UTF-16 or UTF-32 is full of NUL bytes and is text all the same. A
file that starts with the byte-order mark of one of them, or that holds NUL
bytes although its name says text (``.md``, ``.csv``, ``.py`` ...), fails
``utf-8`` and is read by the other cases like any other text file.
"""

from __future__ import annotations

import codecs
import dataclasses
import fnmatch
import functools
import os
import re
import subprocess
from pathlib import Path

from .core import Case, CaseResult, CheckFailed, Context

AREA = "hygiene"
REQUIRED_BINARY = ("png", "npz", "stl", "step", "pdf", "onnx", "pt")
_SKIP_DIRS = {".git", ".venv", "__pycache__", ".pio", ".pytest_cache", "node_modules"}
_SHOWN = 20
# How much of a file is looked at to tell text from binary (as git does).
_HEAD = 8000
# Longest first: the UTF-32 mark of a little-endian file starts with the UTF-16 one.
_WIDE_MARKS = (
    (codecs.BOM_UTF32_LE, "UTF-32"),
    (codecs.BOM_UTF32_BE, "UTF-32"),
    (codecs.BOM_UTF16_LE, "UTF-16"),
    (codecs.BOM_UTF16_BE, "UTF-16"),
)
# Types that are text by their name: NUL bytes in one of these are not a sign
# of a binary file but of text in another encoding.
TEXT_SUFFIXES = frozenset(
    ".c .cfg .cpp .csv .h .hpp .ini .ino .json .kicad_dru .kicad_mod .kicad_pcb .kicad_pro "
    ".kicad_sch .kicad_sym .log .md .net .py .rst .scad .toml .tsv .txt .yaml .yml".split()
)

_NAME = r"(?=[^\\/\s]*[A-Za-z0-9])[^\\/\s\"'<>|*?:,;)]+"
PROFILE_PATH = re.compile(
    r"(?i)(?:"
    # a drive letter, then the Windows profile folder and a name
    r"\b[a-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+"
    + _NAME
    +
    # the same folder as MSYS and WSL spell it
    r"|(?<![\w.-])/(?:mnt/)?[a-z]/Users/"
    + _NAME
    +
    # a home folder on Linux or macOS
    r"|(?<![\w.-])/(?:home|Users)/"
    + _NAME
    + r")"
)
# A name, an at sign and a host with a top-level domain, not followed by "(":
# K@b.flatten() is a matrix product with a method call on its right, written
# without spaces, and no address.
EMAIL = re.compile(
    r"(?<![\w.+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w(-])"
)


def _git_remote(address: str) -> bool:
    """``git@host``: the user name of a git-over-SSH remote on any host, not a person."""
    return address.lower().startswith("git@")


def listed_files(root: Path) -> list[Path]:
    """Files of the repository: tracked, plus new ones git would add."""
    try:
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        proc = None
    if proc is not None and proc.returncode == 0:
        names = [n for n in proc.stdout.decode("utf-8", errors="replace").split("\0") if n]
        return sorted((root / n for n in names if (root / n).is_file()), key=lambda p: p.as_posix())
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not _tool_folder(Path(folder) / d))
        found.extend(Path(folder) / n for n in sorted(names))
    return sorted(found, key=lambda p: p.as_posix())


def _tool_folder(path: Path) -> bool:
    """A folder that holds tooling, not repository content (walk fallback only)."""
    if path.name in _SKIP_DIRS or path.name.endswith(".egg-info"):
        return True
    return (path / "pyvenv.cfg").is_file()  # a virtual environment, whatever its name


def binary_patterns(root: Path) -> list[str]:
    """The path patterns that ``.gitattributes`` marks as binary."""
    path = root / ".gitattributes"
    if not path.is_file():
        return []
    patterns = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.split("#", 1)[0].split()
        if len(parts) >= 2 and ("binary" in parts[1:] or "-text" in parts[1:]):
            patterns.append(parts[0])
    return patterns


@dataclasses.dataclass(frozen=True)
class TextFile:
    """One text file. ``wide`` says why it is not UTF-8 text, where that is known."""

    path: Path
    data: bytes
    wide: str | None = None  # "UTF-16", "UTF-32", or "NUL" where no mark says which

    @functools.cached_property
    def text(self) -> str:
        """The content as text, whatever it is encoded in, as far as it can be read."""
        if self.wide in ("UTF-16", "UTF-32"):
            return self.data.decode(self.wide, errors="replace")
        if self.wide:
            # Most likely UTF-16 without a mark: without the NUL bytes its
            # ASCII part reads as it was written.
            return self.data.replace(b"\0", b"").decode("utf-8", errors="replace")
        return self.data.decode("utf-8", errors="replace")


def marked_binary(name: str, patterns: list[str]) -> bool:
    """True when a ``.gitattributes`` pattern for binary files matches ``name``.

    ``name`` is the path inside the repository, with forward slashes. Case is
    ignored on every system. (git itself ignores it on Windows and macOS only;
    a verdict that follows the system would differ between two checkouts of
    the same commit.)
    """
    path, base = name.lower(), name.rsplit("/", 1)[-1].lower()
    return any(
        fnmatch.fnmatchcase(path, pattern.lower()) or fnmatch.fnmatchcase(base, pattern.lower())
        for pattern in patterns
    )


def _wide(path: Path, data: bytes) -> str | None:
    for mark, name in _WIDE_MARKS:
        if data.startswith(mark):
            return name
    if b"\0" in data[:_HEAD] and path.suffix.lower() in TEXT_SUFFIXES:
        return "NUL"
    return None


def text_files(root: Path) -> list[TextFile]:
    """Every text file of the repository."""
    patterns = binary_patterns(root)
    found = []
    for path in listed_files(root):
        if marked_binary(path.relative_to(root).as_posix(), patterns):
            continue
        data = path.read_bytes()
        wide = _wide(path, data)
        if wide is None and b"\0" in data[:_HEAD]:
            continue  # binary by content
        found.append(TextFile(path, data, wide))
    return found


def _report(ctx: Context, problems: list[str], headline: str) -> None:
    if problems:
        shown = ["    " + p for p in problems[:_SHOWN]]
        if len(problems) > _SHOWN:
            shown.append(f"    ... and {len(problems) - _SHOWN} more")
        raise CheckFailed(f"{headline} ({len(problems)}):\n" + "\n".join(shown), data=problems)


def check_gitattributes(ctx: Context) -> CaseResult:
    path = ctx.root / ".gitattributes"
    if not path.is_file():
        raise CheckFailed(
            ".gitattributes is missing: line endings then depend on each machine's git settings"
        )
    rules = [ln.split("#", 1)[0].split() for ln in path.read_text(encoding="utf-8").splitlines()]
    pinned = any(r[:1] == ["*"] and "text=auto" in r and "eol=lf" in r for r in rules)
    problems = []
    if not pinned:
        problems.append("no '* text=auto eol=lf' rule")
    marked = binary_patterns(ctx.root)
    for extension in REQUIRED_BINARY:
        if f"*.{extension}" not in marked:
            problems.append(f"*.{extension} is not marked binary")
    _report(ctx, problems, ".gitattributes is incomplete")
    return CaseResult(f"LF pinned for text; {len(marked)} binary patterns")


def check_line_endings(ctx: Context) -> CaseResult:
    files = _texts(ctx)
    problems = []
    for file in files:
        if "\r" in file.text:
            crlf = file.text.count("\r\n")
            kind = f"{crlf} CRLF line endings" if crlf else "carriage returns"
            problems.append(f"{ctx.rel(file.path)}: {kind}")
    _report(ctx, problems, "text files that are not LF-only")
    return CaseResult(f"{len(files)} text files, all LF")


def check_utf8(ctx: Context) -> CaseResult:
    files = _texts(ctx)
    problems = []
    for file in files:
        name = ctx.rel(file.path)
        if file.wide == "NUL":
            problems.append(
                f"{name}: NUL bytes in a text file: not UTF-8 (UTF-16 without a byte-order mark?)"
            )
            continue
        if file.wide:
            problems.append(
                f"{name}: {file.wide} text (it starts with a byte-order mark): store it as UTF-8"
            )
            continue
        if file.data.startswith(codecs.BOM_UTF8):
            problems.append(f"{name}: starts with a byte-order mark")
        try:
            file.data.decode("utf-8")
        except UnicodeDecodeError as exc:
            problems.append(f"{name}: not UTF-8 at byte {exc.start}")
    _report(ctx, problems, "text files that are not plain UTF-8")
    return CaseResult(f"{len(files)} text files, all UTF-8")


def _texts(ctx: Context) -> list[TextFile]:
    return ctx.memo("hygiene-text-files", lambda: text_files(ctx.root))


def _matches(ctx: Context, pattern: re.Pattern, harmless=lambda found: False) -> list[str]:
    """``file:line`` of every line with a match that is not ``harmless``."""
    problems = []
    for file in _texts(ctx):
        for number, line in enumerate(file.text.splitlines(), start=1):
            if any(not harmless(m.group(0)) for m in pattern.finditer(line)):
                problems.append(f"{ctx.rel(file.path)}:{number}")
    return problems


def check_profile_paths(ctx: Context) -> CaseResult:
    problems = _matches(ctx, PROFILE_PATH)
    _report(
        ctx, problems, "lines that name a folder in a user profile; use a repository-relative path"
    )
    return CaseResult("no user-profile path")


def check_email(ctx: Context) -> CaseResult:
    problems = _matches(ctx, EMAIL, _git_remote)
    _report(ctx, problems, "lines that hold an e-mail address")
    return CaseResult("no e-mail address")


def collect(root: Path) -> list[Case]:
    return [
        Case(AREA, "hygiene::gitattributes", check_gitattributes),
        Case(AREA, "hygiene::line-endings", check_line_endings),
        Case(AREA, "hygiene::utf-8", check_utf8),
        Case(AREA, "hygiene::user-profile-paths", check_profile_paths),
        Case(AREA, "hygiene::e-mail-addresses", check_email),
    ]
