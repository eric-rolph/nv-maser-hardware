"""Gate for the spec area: the vendored design basis matches its recorded hash and loads.

One test per case that ``python -m hwcheck spec`` runs; see docs/VERIFICATION.md.
"""

AREA = "spec"


def test_spec(case, gate):
    gate(case)
