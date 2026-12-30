"""Gate for the cad area: generators reproduce their files; models render to buildable solids.

One test per case that ``python -m hwcheck cad`` runs; see docs/VERIFICATION.md.
"""

AREA = "cad"


def test_cad(case, gate):
    gate(case)
