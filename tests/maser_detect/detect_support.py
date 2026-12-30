"""The scripts of the package, imported from their folder, and their committed results.

Not a conftest.py: tests of the harness import their own ``conftest`` by that name, and a
second one would take its place. A test module imports this file before those scripts.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DETECT = REPO / "cad" / "maser-detect"
for folder in (DETECT, DETECT / "analysis"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


def committed(name: str) -> dict:
    """The results file that lies beside the script ``name``."""
    path = DETECT / "analysis" / f"{name}.results.json"
    return json.loads(path.read_text(encoding="utf-8"))
