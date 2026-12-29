"""Gate for the hygiene area: text files are LF and UTF-8, and nothing personal is committed.

One test per case that ``python -m hwcheck hygiene`` runs; see docs/VERIFICATION.md.
"""

AREA = "hygiene"


def test_hygiene(case, gate):
    gate(case)
