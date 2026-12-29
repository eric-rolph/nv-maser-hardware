"""Design rules: what the design basis rules out must not come back.

These tests look at this repository as it is. They are not checks of a file
against itself, as the hwcheck cases are, but of the repository against
decisions of the design basis: the retired electronics, what must not be in
the head, the layout by unit, the interfaces, and numbers of the retired
concept in any text.

Paragraphs marked as history
----------------------------
A text may still name a number of the retired concept where it tells the
history. It says so itself, with a marker that the tests read:

``hwcheck: history``
    anywhere in a paragraph (in a comment of the file's own syntax): that
    paragraph is history. A paragraph is a run of lines without an empty one.
``hwcheck: history from here``
    everything after this line is history, to the end of the file or to a
    line that holds ``hwcheck: history ends``.
"""

from __future__ import annotations

import re

HISTORY = "hwcheck: history"
HISTORY_FROM = "hwcheck: history from here"
HISTORY_ENDS = "hwcheck: history ends"

# The packages of the rebuild plan that work in this repository.
PACKAGES = (
    "hw-foundation",
    "hw-head-mech",
    "hw-maser-module",
    "hw-maser-magnet",
    "hw-head-electronics",
    "hw-base-safety",
    "hw-maser-firmware",
    "hw-procedures",
    "hw-release",
)


def unmarked_hits(text: str, pattern: re.Pattern) -> list[tuple[int, str]]:
    """``(line number, match)`` for every match outside a paragraph marked as history."""
    lines = text.split("\n")
    in_section = False
    section = []
    for line in lines:
        if HISTORY_FROM in line:
            in_section = True
        elif HISTORY_ENDS in line:
            in_section = False
        section.append(in_section)
    hits = []
    start = 0
    while start < len(lines):
        if not lines[start].strip():
            start += 1
            continue
        end = start
        while end < len(lines) and lines[end].strip():
            end += 1
        paragraph = lines[start:end]
        marked = any(HISTORY in line for line in paragraph)
        for offset, line in enumerate(paragraph):
            if marked or section[start + offset]:
                continue
            hits.extend((start + offset + 1, m.group(0)) for m in pattern.finditer(line))
        start = end
    return hits
