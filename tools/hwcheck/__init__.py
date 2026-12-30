"""hwcheck: verification tooling for the NV maser hardware design files.

Run ``python -m hwcheck --help`` for the command line, or see
docs/VERIFICATION.md. The pytest gate in ``tests/`` runs the same cases.
"""

from .core import AREAS, Case, CaseResult, CheckFailed, Context, ToolMissing, find_root
from .runner import collect

__version__ = "0.1.0"

__all__ = [
    "AREAS",
    "Case",
    "CaseResult",
    "CheckFailed",
    "Context",
    "ToolMissing",
    "collect",
    "find_root",
]
