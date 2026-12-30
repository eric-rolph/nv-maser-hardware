"""Writing KiCad files: nested lists become S-expressions.

A list is an expression whose first item is its name. A :class:`Q` is a
quoted string; a plain ``str`` is a bare word; a number is written without
needless zeros. The text is the same on every system and in every run:
there is no time stamp, and identifiers come from :func:`uid`.
"""

from __future__ import annotations

import uuid

_NAMESPACE = uuid.UUID("6f1d2c1a-5b7e-4c1d-9a55-0e6f3a2b9c41")


class Q(str):
    """A string that is written in quotes."""


def uid(*parts: object) -> Q:
    """A stable identifier for the item that ``parts`` name."""
    return Q(str(uuid.uuid5(_NAMESPACE, "/".join(str(part) for part in parts))))


def number(value: float) -> str:
    """A length or an angle with at most six decimals and no trailing zeros."""
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _atom(item) -> str:
    if isinstance(item, Q):
        return '"' + item.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(item, bool):
        return "yes" if item else "no"
    if isinstance(item, (int, float)):
        return number(item)
    return str(item)


def dumps(node: list, indent: int = 0) -> str:
    """The text of an expression, one item per line where it holds expressions."""
    pad = "\t" * indent
    if not any(isinstance(item, list) for item in node):
        return pad + "(" + " ".join(_atom(item) for item in node) + ")"
    head = [item for item in node if not isinstance(item, list)]
    lines = [pad + "(" + " ".join(_atom(item) for item in head)]
    lines += [dumps(item, indent + 1) for item in node if isinstance(item, list)]
    lines.append(pad + ")")
    return "\n".join(lines)
