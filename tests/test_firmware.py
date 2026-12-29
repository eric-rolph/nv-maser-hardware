"""Gate for the firmware area: PlatformIO projects build, fit their limits and pass host tests.

One test per case that ``python -m hwcheck firmware`` runs; see docs/VERIFICATION.md.
"""

AREA = "firmware"


def test_firmware(case, gate):
    gate(case)
