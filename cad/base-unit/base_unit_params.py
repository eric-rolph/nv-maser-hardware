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
FIRST_ISSUE = "DB-2026-12-29"


@functools.lru_cache(maxsize=1)
def _pending() -> dict:
    return yaml.safe_load((HERE / "_pending_basis.yaml").read_text(encoding="utf-8"))["values"]


def pending(key: str):
    """A number that the first issue of the design basis lacks or has superseded.

    It comes from ``_pending_basis.yaml`` while the first issue is vendored, and from
    the vendored basis as soon as a later issue holds the key.
    """
    vendored = spec.load()
    if vendored["basis_id"] != FIRST_ISSUE and key in vendored:
        return vendored.value(key)
    return _pending()[key]["value"]


def basis(key: str):
    return spec.load().value(key)


INCH = 25.4

# --------------------------------------------------------------------------- #
# supplies
# --------------------------------------------------------------------------- #
GRADIENT_RAIL_V = 28.0  # Acopian B28G110; README.md of pcb/gradient-amp says why not 24 V
RF_RAIL_V = 48.0  # Acopian B48GT60; pulsed mode of the Tomco module
CONSOLE_RAIL_V = 5.0  # Acopian B5G210
GRADIENT_BANK_F = 10e-3  # one CDE CGS103U075V3C, 41 mohm at 120 Hz
RF_BANK_F = 10e-3  # the same part
BANK_ESR = 0.041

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
DECK_STANDOFF = 70.0
DECK_X, DECK_Y = PLATE_X, 48.0
DECK_Z = PLATE_Z + PLATE_T + DECK_STANDOFF

# --------------------------------------------------------------------------- #
# bought modules: size (x, y, z), place of the lower front left corner, and where the
# size comes from. The place is in the coordinates of the enclosure.
# --------------------------------------------------------------------------- #
G5 = (5.12 * INCH, 5.09 * INCH, 3.44 * INCH)  # Acopian case G5, drawing on the maker's page
G5_HOLES = (4.5 * INCH, 3.0 * INCH, 1.0 * INCH)  # across, along, first pair behind the terminal face; 8-32
EB20 = (3.53 * INCH, 2.53 * INCH, 2.43 * INCH)  # Acopian case EB-20, same source
EB20_HOLES = (3.20 * INCH, 2.20 * INCH)  # 4-40
TOROID_D, TOROID_H = 123.0, 60.0  # Triad VPM240-1040, series data sheet of 2019-06-03
BUCK = (3.312 * INCH, 2.00 * INCH, 1.937 * INCH)  # Triad F-16X, data sheet of 2023-04-28
BUCK_HOLES = 2.812 * INCH  # apart, along the length; 0.187 in
CONSOLE_BOX = (187.5, 119.5, 56.0)  # Hammond 1590D
RF_MODULE = (7.9 * INCH, 4.7 * INCH, 1.5 * INCH)  # Tomco BTM00250-AlphaS as a dealer lists it: UNVERIFIED
GRADIENT_BOARD = (200.0, 130.0)  # outline in the job file of CAMOutputs 1.2
GRADIENT_BOARD_T = 2.0
GRADIENT_BOARD_H = 72.0  # with its heat sinks: estimate, the height of the sinks was not read
CAPACITOR_D, CAPACITOR_L = 2.0 * INCH, 79.5  # CDE CGS103U075V3C is 2.000 x 3.125 in
ISOLATOR = (29.0, 65.0, 23.0)  # MED MI 1005, shop page of the vendor
SAFETY_BOARD = (100.0, 125.0, 45.0)  # reserved for hw-base-safety
GAIN_BOARD = (78.0, 125.0, 45.0)  # reserved for hw-base-safety

_Z = PLATE_Z + PLATE_T
_TOP = DECK_Z + DECK_T
BOARD_STANDOFF = 10.0
PLACES = {
    "supply_gradient": (15.0, 358.0, _Z),
    "supply_rf": (149.0, 358.0, _Z),
    "supply_console": (15.0, 227.0, _Z),
    "supply_analogue": (300.0, 209.0, _Z),
    "transformer": (344.5, 418.0, _Z),  # its axis
    "transformer_buck": (300.0, 289.5, _Z),
    "capacitor_gradient": (165.0, 237.0, _Z + CAPACITOR_D / 2 + 1.0),  # its axis, from its end
    "capacitor_rf": (165.0, 301.0, _Z + CAPACITOR_D / 2 + 1.0),
    "console_box": (214.0, 60.5, DECK_Z - CONSOLE_BOX[2]),
    "rf_module": (10.5, 60.5, DECK_Z - RF_MODULE[2]),
    "gradient_amp": (12.0, 60.0, _TOP + BOARD_STANDOFF),
    "safety_board": (219.0, 62.0, _TOP + BOARD_STANDOFF),
    "gain_board": (324.0, 62.0, _TOP + BOARD_STANDOFF),
    "isolator": (290.0, INNER_D - 65.0, _Z + 14.5),
}


G5_TERMINALS = 0.78 * INCH  # terminal strip and fuse stand this far out of the terminal face
TERMINALS_TO_THE_BACK = ("supply_gradient", "supply_rf")


def supply_holes(name: str) -> list[tuple[float, float]]:
    """The bottom holes of a G5 case, whose terminal face looks to the front or to the back."""
    place = PLACES[name]
    across, along, first = G5_HOLES
    if name in TERMINALS_TO_THE_BACK:
        first = G5[1] - first - along
    x, y = place[0] + (G5[0] - across) / 2, place[1] + first
    return [(x + i * across, y + j * along) for i in (0, 1) for j in (0, 1)]


def analogue_supply_holes() -> list[tuple[float, float]]:
    x, y, _z = PLACES["supply_analogue"]
    across, along = EB20_HOLES
    x, y = x + (EB20[0] - across) / 2, y + (EB20[1] - along) / 2
    return [(x + i * across, y + j * along) for i in (0, 1) for j in (0, 1)]


def bucking_transformer_holes() -> list[tuple[float, float]]:
    """The two holes of the feet of the small transformer, taken as centred on its outline."""
    x, y, _z = PLACES["transformer_buck"]
    return [(x + (BUCK[0] + side * BUCK_HOLES) / 2, y + BUCK[1] / 2) for side in (-1, 1)]


def strap_slots() -> list[tuple[float, float]]:
    """Centres of the slots for the straps that hold the two capacitors: a pair per strap."""
    found = []
    for name in ("capacitor_gradient", "capacitor_rf"):
        x, y, _z = PLACES[name]
        found += [(x + along, y + side * (CAPACITOR_D / 2 + 3.5)) for along in (20.0, 60.0) for side in (-1, 1)]
    return found


def gradient_board_holes() -> list[tuple[float, float]]:
    """The five 4.0 mm holes of the board, from its drill file (CAMOutputs 1.2), placed on the deck.

    The board lies with its coil connectors to the front: its Y runs along x of the
    enclosure and its X from the back to the front.
    """
    x0, y0, _z = PLACES["gradient_amp"]
    holes = [(7.0, 7.0), (123.0, 7.0), (7.0, 155.0), (75.0, 193.0), (123.0, 193.0)]
    return [(x0 + y, y0 + GRADIENT_BOARD[1] - x) for x, y in holes]


def reserved_board_holes(name: str) -> list[tuple[float, float]]:
    """M3 holes 4 mm inside the outline: the interface that the boards of hw-base-safety are drawn to."""
    size = {"safety_board": SAFETY_BOARD, "gain_board": GAIN_BOARD}[name]
    x, y, _z = PLACES[name]
    return [(x + i, y + j) for i in (4.0, size[0] - 4.0) for j in (4.0, size[1] - 4.0)]


def console_box_holes() -> list[tuple[float, float]]:
    x, y, _z = PLACES["console_box"]
    return [(x + i, y + j) for i in (20.0, CONSOLE_BOX[0] - 20.0) for j in (20.0, CONSOLE_BOX[1] - 20.0)]


TAP_M4, TAP_M3 = 3.3, 2.5  # tapping drills
POST_D, POST_XY = 12.0, [(14.0, 53.0), (207.6, 53.0), (401.0, 53.0), (14.0, 193.0), (207.6, 193.0), (401.0, 193.0)]
PLATE_FIXING_XY = [(20.0, 25.0), (395.0, 25.0), (157.0, 343.0), (285.0, 330.0), (20.0, 530.0), (395.0, 530.0)]

# --------------------------------------------------------------------------- #
# tether and its clamp at the front panel
# --------------------------------------------------------------------------- #
TETHER_XZ = (300.0, 118.0)
TETHER_HOLE_D = 26.0
TETHER_OD = 16.0
CLAMP = (56.0, 30.0)  # width, depth
CLAMP_BASE_H, CLAMP_CAP_H = 22.0, 16.0
CLAMP_GAP = 1.5
CLAMP_BORE_D = TETHER_OD - 0.5
CLAMP_SCREW_X = 20.0

# panels: features in the coordinates of the enclosure, (x, z) of the centre
STOP_XZ, STOP_D = (60.0, 128.0), 22.3
RESET_XZ, RESET_D = (105.0, 128.0), 16.2
LEDS_XZ, LED_D = [(145.0, 128.0), (170.0, 128.0), (195.0, 128.0)], 8.0
INLET_XZ, INLET_CUT = (345.0, 60.0), (28.0, 47.0)  # Schurter KM: cut-out 47 x 28 mm
INLET_POCKET, INLET_POCKET_DEPTH = (38.0, 57.0), 0.7  # leaves the 2.5 mm that the snap-in version takes
EARTH_XZ, EARTH_D = (385.0, 30.0), 5.3
LAN_XZ, LAN_CUT = (304.5, 35.0), (20.0, 18.0)
PORTS_XZ, PORT_D = [(40.0, 135.0), (70.0, 135.0), (100.0, 135.0)], 16.0
VENTS_XZ, VENT_SIZE = [(150.0 + 12.0 * i, 135.0) for i in range(12)], (5.0, 45.0)
