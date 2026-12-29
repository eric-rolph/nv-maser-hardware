"""Parameter library of the base unit: every size and rating that more than one file uses.

Design numbers of the device come from the design basis (``hwcheck.spec``), those it
does not hold yet from ``_pending_basis.yaml``. Sizes of bought parts are those of the
page or data sheet named beside them. Millimetres, volts, amperes, watts.
Nothing here has been measured.
"""

from __future__ import annotations

import functools
from pathlib import Path

import yaml
from hwcheck import spec

HERE = Path(__file__).resolve().parent


@functools.lru_cache(maxsize=1)
def _pending() -> dict:
    return yaml.safe_load((HERE / "_pending_basis.yaml").read_text(encoding="utf-8"))["values"]


def pending(key: str):
    """A number of the design basis: from the vendored copy if it has the key, else from ``_pending_basis.yaml``."""
    basis = spec.load()
    entry = _pending()[key]
    if key in basis and entry["state"] != "reissue":
        return basis.value(key)
    return entry["value"]


def basis(key: str):
    return spec.load().value(key)


INCH = 25.4

# --------------------------------------------------------------------------- #
# supplies
# --------------------------------------------------------------------------- #
GRADIENT_RAIL_V = 28.0  # Acopian B28G110; README.md of pcb/gradient-amp says why not 24 V
RF_RAIL_V = 48.0  # Acopian B48GT60; pulsed mode of the Tomco module
CONSOLE_RAIL_V = 5.0  # Acopian B5G210
GRADIENT_BANK_F = 22e-3
RF_BANK_F = 10e-3

# --------------------------------------------------------------------------- #
# enclosure: Hammond RM4U1922VBK. Overall 7.00 x 16.60 x 22.00 in, side, front and
# rear panels 0.125 in, top and bottom 0.064 in (data sheet "RM Series").
# x to the right, y from the front to the back, z up; origin at the inner lower front
# left corner of the enclosure.
# --------------------------------------------------------------------------- #
ENCLOSURE_W, ENCLOSURE_H, ENCLOSURE_D = 16.60 * INCH, 7.00 * INCH, 22.00 * INCH
PANEL_T = 3.2
SIDE_T = 3.2
COVER_T = 1.6
INNER_W = ENCLOSURE_W - 2 * SIDE_T
INNER_H = ENCLOSURE_H - 2 * COVER_T
INNER_D = ENCLOSURE_D - 2 * PANEL_T

# mounting plate on the bottom cover, deck over the front third of it
PLATE_T = 3.0
PLATE_W, PLATE_D = 400.0, 535.0
PLATE_X, PLATE_Y, PLATE_Z = (INNER_W - PLATE_W) / 2, 8.5, 6.0  # on 6 mm insulating spacers
DECK_T = 3.0
DECK_W, DECK_D = 400.0, 150.0
DECK_STANDOFF = 65.0
