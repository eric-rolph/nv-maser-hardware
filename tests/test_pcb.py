"""Gate for the pcb area: schematic generators emit netlists; KiCad files pass ERC and DRC.

One test per case that ``python -m hwcheck pcb`` runs; see docs/VERIFICATION.md.
"""

AREA = "pcb"


def test_pcb(case, gate):
    gate(case)
