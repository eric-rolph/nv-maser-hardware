"""Fixtures of the design-rule tests: the basis, the files and scratch copies.

What the tests share beyond fixtures (the history markers, the package list)
is in ``rules_support.py``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hwcheck import hygiene, spec


@pytest.fixture(scope="session")
def basis(repo):
    return spec.load(repo)


@pytest.fixture(scope="session")
def tracked(repo) -> list[str]:
    """Every file of the repository (tracked, or new and not ignored), with forward slashes."""
    return [path.relative_to(repo).as_posix() for path in hygiene.listed_files(repo)]


@pytest.fixture(scope="session")
def texts(repo) -> dict[str, str]:
    """``{path: content}`` of every text file of the repository."""
    return {file.path.relative_to(repo).as_posix(): file.text for file in hygiene.text_files(repo)}


@pytest.fixture
def scratch_copy(repo, tmp_path):
    """``scratch_copy("spec", "bom/RULES.yaml")`` -> a scratch repository holding copies of these."""

    def make(*names: str) -> Path:
        root = tmp_path / "copy"
        for name in names:
            source, target = repo / name, root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copyfile(source, target)
        return root

    return make
