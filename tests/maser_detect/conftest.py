"""The scripts of the package, imported from their folder, and their committed results."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DETECT = REPO / "cad" / "maser-detect"
for folder in (DETECT, DETECT / "analysis"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


@pytest.fixture(scope="session")
def detect_dir():
    return DETECT


@pytest.fixture(scope="session")
def committed():
    """``committed("level_plan")`` -> the results file that lies beside the script."""

    def read(name: str) -> dict:
        path = DETECT / "analysis" / f"{name}.results.json"
        return json.loads(path.read_text(encoding="utf-8"))

    return read
