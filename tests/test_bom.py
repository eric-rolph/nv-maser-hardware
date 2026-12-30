"""Gate for the bom area: parts lists are well formed, totalled and tied to drawings and netlists.

One test per case that ``python -m hwcheck bom`` runs; see docs/VERIFICATION.md.
"""

AREA = "bom"


def test_bom(case, gate):
    gate(case)
