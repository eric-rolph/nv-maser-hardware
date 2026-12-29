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
"""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from pathlib import Path

from .core import Case, CaseResult, CheckFailed, Context

AREA = "hygiene"
REQUIRED_BINARY = ("png", "npz", "stl", "step", "pdf", "onnx", "pt")
_SKIP_DIRS = {".git", ".venv", "__pycache__", ".pio", ".pytest_cache", "node_modules"}
_SHOWN = 20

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
EMAIL = re.compile(
    r"(?<![\w.+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])"
)
# Not a person's address: the user name of every git-over-SSH remote.
EMAIL_ALLOWED = {"git@github.com"}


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


def text_files(root: Path) -> list[tuple[Path, bytes]]:
    """``(path, bytes)`` of every text file of the repository."""
    patterns = binary_patterns(root)
    found = []
    for path in listed_files(root):
        if marked_binary(path.relative_to(root).as_posix(), patterns):
            continue
        data = path.read_bytes()
        if b"\0" in data[:8000]:
            continue
        found.append((path, data))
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
    for path, data in files:
        if b"\r" in data:
            crlf = data.count(b"\r\n")
            kind = f"{crlf} CRLF line endings" if crlf else "carriage returns"
            problems.append(f"{ctx.rel(path)}: {kind}")
    _report(ctx, problems, "text files that are not LF-only")
    return CaseResult(f"{len(files)} text files, all LF")


def check_utf8(ctx: Context) -> CaseResult:
    files = _texts(ctx)
    problems = []
    for path, data in files:
        if data.startswith(b"\xef\xbb\xbf"):
            problems.append(f"{ctx.rel(path)}: starts with a byte-order mark")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            problems.append(f"{ctx.rel(path)}: not UTF-8 at byte {exc.start}")
    _report(ctx, problems, "text files that are not plain UTF-8")
    return CaseResult(f"{len(files)} text files, all UTF-8")


def _texts(ctx: Context) -> list[tuple[Path, bytes]]:
    return ctx.memo("hygiene-text-files", lambda: text_files(ctx.root))


def _matches(ctx: Context, pattern: re.Pattern, allowed: set[str] = frozenset()) -> list[str]:
    problems = []
    for path, data in _texts(ctx):
        text = data.decode("utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), start=1):
            if any(m.group(0).lower() not in allowed for m in pattern.finditer(line)):
                problems.append(f"{ctx.rel(path)}:{number}")
    return problems


def check_profile_paths(ctx: Context) -> CaseResult:
    problems = _matches(ctx, PROFILE_PATH)
    _report(
        ctx, problems, "lines that name a folder in a user profile; use a repository-relative path"
    )
    return CaseResult("no user-profile path")


def check_email(ctx: Context) -> CaseResult:
    problems = _matches(ctx, EMAIL, EMAIL_ALLOWED)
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
