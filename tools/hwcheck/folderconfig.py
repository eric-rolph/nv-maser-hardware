"""``hwcheck.yaml``: what a board folder or a firmware project declares.

A board folder may declare how its netlist maps to a parts list and which
ERC or DRC severities fail the check. A firmware project declares its flash
and RAM limits. The keys are described in docs/VERIFICATION.md.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from .core import CheckFailed

FILENAME = "hwcheck.yaml"


def load(folder: Path) -> dict:
    """The declarations of ``folder`` (empty when it has no ``hwcheck.yaml``)."""
    path = folder / FILENAME
    if not path.is_file():
        return {}
    try:
        doc = yaml.safe_load(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise CheckFailed(f"{FILENAME}: not UTF-8 text (byte {exc.start})") from exc
    except yaml.YAMLError as exc:
        raise CheckFailed(f"{FILENAME}: not valid YAML: {exc}") from exc
    if doc is None:
        return {}
    if not isinstance(doc, dict):
        raise CheckFailed(f"{FILENAME}: the file must be a mapping")
    return doc


def severities(folder: Path, section: str) -> tuple[str, ...]:
    """What fails the ERC or DRC check (default: errors only).

    ``error`` and ``warning`` are KiCad's severities. ``exclusion`` stands for
    the violations that the designer excluded in KiCad, whatever their severity.
    """
    block = load(folder).get(section, {})
    if not isinstance(block, dict):
        raise CheckFailed(f"{FILENAME}: '{section}' must be a mapping")
    fail_on = block.get("fail_on", ["error"])
    allowed = {"error", "warning", "exclusion"}
    if not isinstance(fail_on, list) or not fail_on or not set(fail_on) <= allowed:
        raise CheckFailed(
            f"{FILENAME}: {section}.fail_on must list 'error', 'warning' and/or 'exclusion'"
        )
    return tuple(fail_on)
