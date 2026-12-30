"""hygiene cases on throw-away folders.

The sample paths and addresses are put together at run time, so that this
file itself holds none and passes the checks it tests.
"""

import shutil
import subprocess

import pytest

from hwcheck import hygiene
from hwcheck.core import CheckFailed

AT = "@"
WINDOWS_PROFILE = "C:" + "\\Users\\" + "someone" + "\\project\\part.scad"
WINDOWS_PROFILE_SLASHES = "D:" + "/Users/" + "someone" + "/project"
MSYS_PROFILE = "/c" + "/Users/" + "someone" + "/project"
LINUX_HOME = "/home" + "/someone/project"
MAC_HOME = "/Users" + "/someone/project"
ADDRESS = "first.last" + AT + "example.org"

GITATTRIBUTES = "* text=auto eol=lf\n" + "".join(
    f"*.{ext} binary\n" for ext in hygiene.REQUIRED_BINARY
)


def case(root, name):
    return next(c for c in hygiene.collect(root) if c.id == f"hygiene::{name}")


def failing(root, context, name) -> list[str]:
    with pytest.raises(CheckFailed) as failure:
        case(root, name).execute(context(root))
    return failure.value.data


def test_a_clean_folder_passes_every_case(make_repo, context):
    root = make_repo(
        {
            ".gitattributes": GITATTRIBUTES,
            "README.md": "# Part\n\nµm and ± are fine.\n",
            "cad/a.scad": "cube(1);\n",
        }
    )
    ctx = context(root)
    for name in (
        "gitattributes",
        "line-endings",
        "utf-8",
        "user-profile-paths",
        "e-mail-addresses",
    ):
        case(root, name).execute(ctx)


def test_crlf_and_lone_carriage_returns_are_found(make_repo, context):
    root = make_repo(
        {"ok.md": "fine\n", "docs/crlf.md": b"one\r\ntwo\r\n", "old-mac.txt": b"one\rtwo\r"}
    )
    assert failing(root, context, "line-endings") == [
        "docs/crlf.md: 2 CRLF line endings",
        "old-mac.txt: carriage returns",
    ]


def test_non_utf8_text_and_a_byte_order_mark_are_found(make_repo, context):
    root = make_repo(
        {
            "latin1.md": "caf\xe9\n".encode("latin-1"),
            "bom.csv": b"\xef\xbb\xbfPart,Qty\n",
            "ok.md": "café\n",
        }
    )
    assert failing(root, context, "utf-8") == [
        "bom.csv: starts with a byte-order mark",
        "latin1.md: not UTF-8 at byte 3",
    ]


def test_binary_files_are_left_alone(make_repo, context):
    root = make_repo(
        {
            ".gitattributes": GITATTRIBUTES,
            "map.npz": b"PK\x03\x04\r\n" + ADDRESS.encode(),  # marked binary by its type
            "blob.dat": b"\x00\x01\r\n\xff",  # binary by content
            "part.stl": b"solid ascii\r\nendsolid\r\n",  # marked binary although it is text
        }
    )
    ctx = context(root)
    for name in ("line-endings", "utf-8", "e-mail-addresses"):
        case(root, name).execute(ctx)


def test_binary_types_are_recognised_whatever_the_case_of_the_suffix(make_repo, context):
    """CAD tools on Windows write PART.STL: the verdict may not depend on the system."""
    root = make_repo(
        {
            ".gitattributes": "* text=auto eol=lf\n*.stl binary\n*.PDF binary\n",
            "cad/PART.STL": b"solid ascii\r\nendsolid\r\n",
            "cad/Part2.Stl": b"solid ascii\r\nendsolid\r\n",
            "docs/drawing.pdf": b"%PDF-1.7\r\n",
            "docs/NOTES.MD": b"text, whatever the case of its suffix\r\n",
        }
    )
    assert failing(root, context, "line-endings") == ["docs/NOTES.MD: 1 CRLF line endings"]


def test_text_in_utf16_or_utf32_is_not_taken_for_a_binary_file(make_repo, context):
    """Windows PowerShell 5 redirects into UTF-16: full of NUL bytes, and text all the same."""
    note = f"first line\r\nMaintainer: <{ADDRESS}>\r\nsee {LINUX_HOME}\r\n"
    root = make_repo(
        {
            ".gitattributes": GITATTRIBUTES,
            "docs/notes.txt": note.encode("utf-16"),  # with a byte-order mark
            "docs/table.csv": note.encode("utf-16-le"),  # without one, in a type that is text
            "docs/wide.log": note.encode("utf-32"),
            "blob.dat": b"\x00\x01\r\n\xff",  # no mark, no text type: binary by content
            "map.npz": note.encode("utf-16"),  # marked binary: never looked into
        }
    )
    assert failing(root, context, "utf-8") == [
        "docs/notes.txt: UTF-16 text (it starts with a byte-order mark): store it as UTF-8",
        "docs/table.csv: NUL bytes in a text file: not UTF-8 (UTF-16 without a byte-order mark?)",
        "docs/wide.log: UTF-32 text (it starts with a byte-order mark): store it as UTF-8",
    ]
    wide = ["docs/notes.txt", "docs/table.csv", "docs/wide.log"]
    # What is written in them is read all the same.
    assert failing(root, context, "line-endings") == [f"{n}: 3 CRLF line endings" for n in wide]
    assert failing(root, context, "e-mail-addresses") == [f"{n}:2" for n in wide]
    assert failing(root, context, "user-profile-paths") == [f"{n}:3" for n in wide]
    # With a mark the text is decoded as what it is, not only its ASCII part.
    for encoding, name in (("utf-16", "UTF-16"), ("utf-32", "UTF-32")):
        marked = hygiene.TextFile(root / "x.txt", "50 \u00b5m \u00b1 1\n".encode(encoding), name)
        assert marked.text == "50 \u00b5m \u00b1 1\n"


@pytest.mark.parametrize(
    "path", [WINDOWS_PROFILE, WINDOWS_PROFILE_SLASHES, MSYS_PROFILE, LINUX_HOME, MAC_HOME]
)
def test_a_path_into_a_user_profile_is_found(make_repo, context, path):
    root = make_repo(
        {
            "docs/build.md": f"first line\nopen `{path}` to see it\n",
            "cad/gen.py": f'OUT = r"{path}"\n',
        }
    )
    assert failing(root, context, "user-profile-paths") == ["cad/gen.py:1", "docs/build.md:2"]


@pytest.mark.parametrize(
    "text",
    [
        "C:" + "/Users/" + "<name>/project",  # a placeholder, not a person
        "C:" + "/Users/" + "...",
        "/home" + "/...",
        "https://example.org" + "/home" + "/page",
        "docs" + "/home" + "/index.md",
        "~/project and %TEMP% name no person",
    ],
)
def test_placeholders_and_ordinary_paths_are_not_flagged(text):
    assert hygiene.PROFILE_PATH.search(text) is None


def test_an_e_mail_address_is_found_and_the_report_does_not_repeat_it(make_repo, context):
    root = make_repo({"AUTHORS.md": f"Maintainer: <{ADDRESS}>\n", "ok.md": "nothing here\n"})
    with pytest.raises(CheckFailed) as failure:
        case(root, "e-mail-addresses").execute(context(root))
    assert failure.value.data == ["AUTHORS.md:1"]
    assert ADDRESS not in str(failure.value)


@pytest.mark.parametrize(
    "text",
    [
        "uses: actions/checkout" + AT + "v7",
        "lib_deps = vendor/Some Sensor Library" + AT + "^1.0.3",
        AT + "pytest.mark.parametrize",
        "git" + AT + "github.com:owner/repository.git",
        "git" + AT + "gitlab.com:owner/repository.git",
        "ssh://git" + AT + "codeberg.org/owner/repository.git",
        "y = a " + AT + " b.T",
        # A matrix product written without spaces, with a method call on its right.
        "x = K" + AT + "b.flatten()",
        "y = W" + AT + "x.reshape(-1) + c",
    ],
)
def test_version_pins_decorators_and_git_remotes_are_not_addresses(make_repo, context, text):
    root = make_repo({"file.txt": text + "\n"})
    case(root, "e-mail-addresses").execute(context(root))


@pytest.mark.parametrize(
    "text",
    [
        f"({ADDRESS})",
        f"mailto:{ADDRESS}",
        f'notify("{ADDRESS}")',
        f"write to {ADDRESS}.",
        "le" + "git" + AT + "example.org",  # a name that ends in git is not the git user
    ],
)
def test_an_address_is_found_in_prose_in_markup_and_in_code(make_repo, context, text):
    root = make_repo({"file.txt": text + "\n"})
    assert failing(root, context, "e-mail-addresses") == ["file.txt:1"]


def test_gitattributes_must_pin_lf_and_mark_the_binary_types(make_repo, context):
    root = make_repo({"README.md": "x\n"})
    with pytest.raises(CheckFailed, match=".gitattributes is missing"):
        case(root, "gitattributes").execute(context(root))
    root = make_repo({".gitattributes": "* text=auto\n*.png binary\n"})
    problems = failing(root, context, "gitattributes")
    assert "no '* text=auto eol=lf' rule" in problems
    assert "*.npz is not marked binary" in problems and "*.png is not marked binary" not in problems


def test_outside_git_tool_folders_and_virtual_environments_are_skipped(make_repo, context):
    root = make_repo(
        {
            "README.md": "fine\n",
            "env311/pyvenv.cfg": "home = somewhere\n",
            "env311/Lib/site-packages/pkg/METADATA": b"Author-email: x\r\n",
            ".git/config": b"[core]\r\n",
            "tools/pkg.egg-info/PKG-INFO": b"Name: pkg\r\n",
            "__pycache__/x.pyc": b"\r\n",
        }
    )
    assert [p.name for p in hygiene.listed_files(root)] == ["README.md"]
    case(root, "line-endings").execute(context(root))


def test_in_a_git_checkout_ignored_files_are_skipped_and_new_files_are_checked(make_repo, context):
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    root = make_repo(
        {
            ".gitignore": "build/\n",
            "tracked.md": "fine\n",
            "new.md": b"not yet added\r\n",
            "build/output.log": b"ignored\r\n",
        }
    )
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "tracked.md", ".gitignore"], check=True)
    assert failing(root, context, "line-endings") == ["new.md: 1 CRLF line endings"]
