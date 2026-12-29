"""The list of known defects: checks that fail today for a recorded reason.

The list lives in ``tests/known_defects.yaml``. Each entry names one case,
the audit finding that explains the failure and a pattern that the failure
message must match. The pytest gate turns every entry into a strict expected
failure, so an entry has to be deleted when its artefact is fixed or removed,
and a failure for any *other* reason is still a failure.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import yaml

REGISTRY_PATH = "tests/known_defects.yaml"
REASON_TEMPLATE = "AUDIT: {audit}; replaced by a later package"


class RegistryError(ValueError):
    """The known-defect list is malformed."""


@dataclasses.dataclass(frozen=True)
class KnownDefect:
    case_id: str
    audit: str
    source: str
    match: str

    @property
    def reason(self) -> str:
        return REASON_TEMPLATE.format(audit=self.audit)

    def explains(self, message: str) -> bool:
        """True when a failure message is the failure this entry records."""
        return re.search(self.match, message, flags=re.DOTALL) is not None


def parse(text: str, origin: str = REGISTRY_PATH) -> dict[str, KnownDefect]:
    try:
        doc = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise RegistryError(f"{origin}: not valid YAML: {exc}") from exc
    malformed = RegistryError(f"{origin}: expected a mapping with a 'defects' list")
    if not isinstance(doc, dict):
        raise malformed
    groups = doc.get("defects", [])
    if groups is None:
        # 'defects:' with nothing below it is what is left when the last entry
        # is deleted: an empty list, like 'defects: []' and like an empty file.
        groups = []
    if not isinstance(groups, list):
        raise malformed
    known: dict[str, KnownDefect] = {}
    for number, group in enumerate(groups, start=1):
        where = f"{origin}: defect {number}"
        if not isinstance(group, dict):
            raise RegistryError(f"{where}: expected a mapping")
        audit = group.get("audit")
        source = group.get("source")
        cases = group.get("cases")
        if not isinstance(audit, str) or not audit.strip():
            raise RegistryError(f"{where}: 'audit' must be the finding title")
        if not isinstance(source, str) or not source.strip():
            raise RegistryError(f"{where}: 'source' must name the audit area")
        if not isinstance(cases, list) or not cases:
            raise RegistryError(f"{where}: 'cases' must be a non-empty list")
        for entry in cases:
            if not isinstance(entry, dict):
                raise RegistryError(f"{where}: each case needs 'id' and 'match'")
            case_id = entry.get("id")
            match = entry.get("match")
            if not isinstance(case_id, str) or not case_id:
                raise RegistryError(f"{where}: a case has no 'id'")
            if not isinstance(match, str) or not match:
                raise RegistryError(f"{where}: case {case_id!r} has no 'match' pattern")
            try:
                re.compile(match)
            except re.error as exc:
                raise RegistryError(f"{where}: case {case_id!r}: bad pattern: {exc}") from exc
            if case_id in known:
                raise RegistryError(f"{where}: case {case_id!r} is listed twice")
            known[case_id] = KnownDefect(
                case_id=case_id, audit=audit.strip(), source=source.strip(), match=match
            )
    return known


def load(root: Path) -> dict[str, KnownDefect]:
    """The known defects of the repository at ``root`` (empty if no list)."""
    path = root / REGISTRY_PATH
    if not path.is_file():
        return {}
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RegistryError(f"{REGISTRY_PATH}: not UTF-8 text (byte {exc.start})") from exc
    return parse(text, origin=REGISTRY_PATH)
