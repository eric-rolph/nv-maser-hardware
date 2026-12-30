"""Placement, copper areas and high-current tracks of the driver board.

Millimetres from the top left corner of the outline, x to the right, y down.

From the top edge downwards the board is ordered by its heat and its
currents: coil terminals; the band of the NPN transistors, whose tabs lie on
+5 V; the output resistors; the band of the PNP transistors, whose tabs lie
on -5 V; sense resistors and amplifiers; switches, converters and
references; and the processor board, which hangs below the lower part. The
tabs of one kind share one net, so their heat spreads over one continuous
area of the bottom copper. The sense resistors return into the ground plane
of the amplifiers, not into the bands.
"""

from __future__ import annotations

import circuit
import nucleo
import params as p
from boardext import Board

WIDTH, HEIGHT = 175.0, 172.0
STAGE_X0, PITCH = 20.0, 16.5
UPPER_END = 102.0  # lower edge of the part that carries the stages
LOWER_X = (52.0, 151.5)  # the part above the processor board
NUCLEO_PIN1 = (143.0, 105.0)  # CN11 pin 1; the processor board is turned so that CN11 is nearest
PLUS_BAND = (11.2, 27.2)
MINUS_BAND = (42.8, 58.8)
HOLE = 3.2
CORNER_HOLES = [(4.5, 4.5), (170.5, 4.5), (4.5, 97.5), (170.5, 97.5)]
# Fixing holes of the processor board (figure 6 of UM2407), seen from CN11 pin 1: across, along.
NUCLEO_HOLES = [(7.62, -3.81), (55.88, -2.56), (8.89, 72.39), (54.61, 72.39)]

# Places inside a stage: x from the left edge of the stage, y from the top edge of the board.
_LEFT, _RIGHT = 2.4, 14.0
STAGE = {
    "J01": (10.75, 5.5, 180.0),
    "C03": (1.35, 10.6, 90.0),
    "Q01": (6.0, 25.25, 90.0),
    "R08": (10.75, 33.25, 0.0),
    "R05": (3.0, 32.75, 180.0),
    "Q03": (4.0, 35.5, 0.0),
    "R07": (8.25, 35.625, 0.0),
    "R09": (10.75, 38.0, 0.0),
    "R06": (6.5, 40.5, 180.0),
    "Q02": (6.0, 47.75, 270.0),
    "C04": (1.35, 59.9, 270.0),
    "R10": (11.75, 62.25, 180.0),
    "R01": (_LEFT, 64.75, 0.0),
    "R02": (_LEFT, 66.5, 0.0),
    "R03": (_LEFT, 68.25, 180.0),
    "R04": (_LEFT, 70.0, 180.0),
    "C01": (_LEFT, 71.75, 0.0),
    "R19": (_LEFT, 73.5, 180.0),
    "U01": (8.0, 68.75, 0.0),
    "R11": (_RIGHT, 65.25, 0.0),
    "C02": (_RIGHT, 67.0, 180.0),
    "R12": (_RIGHT, 68.75, 180.0),
    "R13": (_RIGHT, 70.5, 0.0),
    "R14": (_RIGHT, 72.25, 0.0),
    "R15": (_RIGHT, 74.0, 0.0),
    "C05": (_RIGHT, 75.75, 180.0),
    "R17": (_RIGHT, 77.5, 0.0),
    "C06": (_RIGHT, 79.25, 0.0),
    "C08": (_RIGHT, 82.0, 0.0),
    "C10": (6.5, 73.5, 0.0),
    "C09": (9.75, 73.5, 180.0),
    "U02": (8.0, 79.75, 0.0),
    "R16": (_LEFT, 76.0, 0.0),
    "R18": (_LEFT, 77.75, 180.0),
    "C07": (_LEFT, 79.5, 180.0),
}

# Everything that exists once.
COMMON = {
    # supply, at the left edge
    "J3": (5.5, 30.0, 270.0),
    "F1": (14.0, 28.0, 0.0),
    "F2": (14.0, 42.0, 0.0),
    "D5": (12.0, 20.0, 180.0),
    "D6": (12.0, 50.0, 0.0),
    "C25": (11.5, 13.0, 180.0),
    "C26": (11.5, 57.0, 0.0),
    # service row: switches under the middle one of their three stages, converters, references
    "U8": (44.75, 94.5, 90.0),
    "C10": (52.5, 92.0, 270.0),
    "U3": (65.0, 94.5, 0.0),
    "R1": (59.75, 92.5, 0.0),
    "R2": (59.75, 94.25, 0.0),
    "R3": (70.25, 92.5, 0.0),
    "R4": (70.25, 94.25, 0.0),
    "C3": (70.25, 90.75, 0.0),
    "C4": (59.75, 96.0, 0.0),
    "U1": (84.0, 94.5, 0.0),
    "C13": (86.75, 99.25, 0.0),
    "C14": (82.25, 89.5, 0.0),
    "C15": (78.25, 91.75, 180.0),
    "U9": (99.25, 94.5, 90.0),
    "C11": (107.0, 92.0, 270.0),
    "R5": (112.0, 91.5, 0.0),
    "R6": (112.0, 93.25, 0.0),
    "C1": (112.0, 95.0, 0.0),
    "R7": (116.5, 91.5, 0.0),
    "R8": (116.5, 93.25, 0.0),
    "C2": (116.5, 95.0, 0.0),
    "U10": (143.75, 94.5, 90.0),
    "C12": (151.5, 92.0, 270.0),
    "U2": (160.5, 94.5, 0.0),
    "C16": (155.0, 92.5, 0.0),
    "C17": (165.75, 93.0, 180.0),
    # between the two rows of the processor board
    "U5": (128.0, 118.0, 0.0),
    "R9": (120.5, 114.5, 0.0),
    "R10": (120.5, 116.25, 0.0),
    "R11": (120.5, 119.75, 0.0),
    "R12": (120.5, 121.5, 0.0),
    "C5": (134.5, 115.0, 0.0),
    "C6": (134.5, 119.0, 0.0),
    "R13": (128.0, 126.0, 0.0),
    "R14": (128.0, 127.75, 0.0),
    "D1": (128.0, 129.75, 0.0),
    "U6": (116.0, 131.0, 0.0),
    "C7": (116.0, 124.5, 0.0),
    "U7": (106.5, 129.0, 0.0),
    "C8": (106.5, 125.5, 0.0),
    "R15": (106.5, 132.5, 0.0),
    "R16": (122.0, 136.5, 0.0),
    "R17": (122.0, 138.25, 0.0),
    "R31": (100.5, 129.0, 0.0),
    "D4": (96.5, 129.0, 180.0),
    "D2": (124.5, 90.75, 0.0),
    "C9": (128.5, 90.75, 0.0),
    "R18": (132.5, 90.75, 0.0),
    "R19": (90.0, 117.0, 0.0),
    "R20": (90.0, 118.75, 0.0),
    "R21": (98.0, 150.0, 0.0),
    "C18": (98.0, 151.75, 0.0),
    "U4": (83.0, 143.0, 0.0),
    "R22": (74.0, 139.0, 0.0),
    "R23": (78.0, 139.0, 0.0),
    "C19": (78.0, 137.25, 0.0),
    "R24": (76.5, 142.0, 0.0),
    "R25": (76.5, 143.75, 0.0),
    "C23": (76.5, 146.0, 0.0),
    "C22": (89.0, 139.0, 0.0),
    "R26": (89.5, 151.0, 0.0),
    "C20": (89.5, 152.75, 0.0),
    "D3": (89.5, 155.5, 0.0),
    "C21": (98.0, 139.0, 0.0),
    "R27": (89.0, 146.5, 0.0),
    "R28": (89.0, 142.5, 0.0),
    "J4": (64.0, 139.0, 0.0),
    "J5": (64.0, 125.0, 0.0),
    "J7": (76.0, 125.0, 0.0),
    "R33": (76.0, 118.5, 90.0),
    "J6": (59.5, 148.0, 270.0),
    "R29": (68.0, 151.0, 0.0),
    "R30": (73.0, 151.0, 0.0),
    "C24": (78.0, 151.0, 0.0),
    "R32": (133.0, 110.5, 0.0),
    "J1": (*NUCLEO_PIN1, 270.0),
    "J2": (NUCLEO_PIN1[0], NUCLEO_PIN1[1] + nucleo.CONNECTOR_DISTANCE_MM, 270.0),
}


def stage_x(n: int) -> float:
    return STAGE_X0 + PITCH * (n - 1)


def build() -> Board:
    """The board with every part in place, its copper areas and its high-current tracks."""
    c = circuit.board()
    b = Board(c, width=WIDTH, height=HEIGHT, copper_layers=int(p.basis("ele_driver_board_layer_count")),
              clearance=0.2, track_width=0.25)  # fmt: skip
    b.outline = [
        (0.0, 0.0), (WIDTH, 0.0), (WIDTH, UPPER_END), (LOWER_X[1], UPPER_END),
        (LOWER_X[1], HEIGHT), (LOWER_X[0], HEIGHT), (LOWER_X[0], UPPER_END), (0.0, UPPER_END),
    ]  # fmt: skip
    for x, y in CORNER_HOLES:
        b.hole(x, y, HOLE)
    for across, along in NUCLEO_HOLES:
        b.hole(NUCLEO_PIN1[0] - along, NUCLEO_PIN1[1] + across, HOLE)
    for n in range(1, p.CHANNELS + 1):
        for key, (x, y, turn) in STAGE.items():
            b.place(f"{key[0]}{n}{key[1:]}", stage_x(n) + x, y, turn)
    for ref, (x, y, turn) in COMMON.items():
        b.place(ref, x, y, turn)
    copper(b)
    legends(b)
    return b


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def copper(b: Board) -> None:
    gap, last = 0.4, STAGE_X0 + PITCH * p.CHANNELS
    (p0, p1), (m0, m1) = PLUS_BAND, MINUS_BAND
    right = WIDTH - 0.5
    column = right - 3.0
    edge = 0.5
    # Bottom: the two bands, the +5 V line to the amplifiers down the right side, and ground.
    bus0, bus1 = m1 + gap, m1 + gap + 1.4
    b.zone("VP5", "B.Cu", [
        (17.5, p0), (right, p0), (right, bus1), (STAGE_X0 - 1.0, bus1), (STAGE_X0 - 1.0, bus0),
        (column, bus0), (column, p1), (17.5, p1),
    ])  # fmt: skip
    b.zone("VN5", "B.Cu", _rect(17.5, m0, column - gap, m1))
    b.zone("GND", "B.Cu", [
        (edge, edge), (right, edge), (right, p0 - gap), (17.5 - gap, p0 - gap), (17.5 - gap, p1 + gap),
        (column - gap, p1 + gap), (column - gap, m0 - gap), (17.5 - gap, m0 - gap), (17.5 - gap, bus1 + gap),
        (right, bus1 + gap), (right, UPPER_END - edge), (LOWER_X[1] - edge, UPPER_END - edge),
        (LOWER_X[1] - edge, HEIGHT - edge), (LOWER_X[0] + edge, HEIGHT - edge), (LOWER_X[0] + edge, UPPER_END - edge),
        (edge, UPPER_END - edge),
    ])  # fmt: skip
    # Top: ground around the amplifiers, the converters and the processor board's connectors.
    b.zone("GND", "F.Cu", [
        (STAGE_X0, 63.9), (last + 0.5, 63.9), (last + 0.5, bus1 + gap), (right, bus1 + gap),
        (right, UPPER_END - edge), (LOWER_X[1] - edge, UPPER_END - edge),
        (LOWER_X[1] - edge, HEIGHT - edge), (LOWER_X[0] + edge, HEIGHT - edge), (LOWER_X[0] + edge, UPPER_END - edge),
        (edge, UPPER_END - edge), (edge, 63.9),
    ])  # fmt: skip
    for n in range(1, p.CHANNELS + 1):
        x = stage_x(n)
        # Heat spreaders under the tabs, joined to the bands by vias beside the tabs.
        b.zone("VP5", "F.Cu", _rect(x + 0.4, p0, x + 11.7, p1))
        b.zone("VN5", "F.Cu", _rect(x + 0.4, m0, x + 11.7, m1))
        for net, ref, rows, away in (
            ("VP5", f"Q{n}01", (13.6, 15.4, 17.2), -7.5), ("VN5", f"Q{n}02", (52.8, 54.6, 56.4), 7.5),
        ):  # fmt: skip
            tab = b.pad(ref, "2")
            b.track(net, [tab, (tab[0], tab[1] + away)], width=5.4)  # solid copper from the tab outwards
            for y in rows:
                for k in range(5):
                    b.via(net, (x + 3.4 + 1.8 * k, y), size=0.8, drill=0.4)
            for y in (tab[1] - 2.4, tab[1], tab[1] + 2.4):
                for dx in (1.4, 10.5):
                    b.via(net, (x + dx, y), size=0.8, drill=0.4)
        # Coil current: out of the emitter resistors, up to the terminal, back down to the sense resistor.
        out, back = f"OUT_{n}", f"RET_{n}"
        terminal_out, terminal_back = b.pad(f"J{n}01", "2"), b.pad(f"J{n}01", "1")
        lane_out, lane_back = x + 13.0, x + 15.25
        b.track(out, [terminal_out, (terminal_out[0], 9.0), (terminal_out[0] + 1.0, 10.0), (lane_out - 1.0, 10.0),
                      (lane_out, 11.0), (lane_out, 38.0), b.pad(f"R{n}09", "2")], width=1.25)  # fmt: skip
        b.track(back, [terminal_back, (lane_back - 1.0, 5.5), (lane_back, 6.5), (lane_back, 61.0),
                       (lane_back, 62.25), b.pad(f"R{n}10", "1")], width=1.25)  # fmt: skip
        b.track(f"EN_{n}", [b.pad(f"Q{n}01", "3"), b.pad(f"R{n}08", "1")], width=1.2)
        ep = b.pad(f"Q{n}02", "3")
        b.track(f"EP_{n}", [ep, (ep[0], 38.5), (ep[0] + 0.5, 38.0), b.pad(f"R{n}09", "1")], width=1.2)
        # Ground end of the sense resistor: into the plane through six vias.
        gx, gy = b.pad(f"R{n}10", "2")
        for dy in (-1.4, 0.0, 1.4):
            for dx in (-1.2, -2.2):
                b.via("GND", (gx + dx, gy + dy), size=0.8, drill=0.4)
            b.track("GND", [(gx, gy + dy), (gx - 2.2, gy + dy)], width=0.8)
    # Supply entry: terminal, fuses, bands.
    b.track("VP5_IN", [b.pad("J3", "1"), (8.0, 28.0), b.pad("F1", "1")], width=2.0)
    b.track("VN5_IN", [b.pad("J3", "3"), (8.0, 42.0), b.pad("F2", "1")], width=2.0)
    plus, minus = b.pad("F1", "2"), b.pad("F2", "2")
    b.zone("VP5", "F.Cu", [(13.0, 11.2), (19.6, 11.2), (19.6, 29.4), (14.6, 29.4), (14.6, 23.0), (13.0, 23.0)])
    b.zone("VN5", "F.Cu", [(14.6, 40.6), (19.6, 40.6), (19.6, 58.8), (13.0, 58.8), (13.0, 47.0), (14.6, 47.0)])
    b.track("VP5", [plus, (18.0, 28.0), (18.0, 20.0)], width=2.0)
    b.track("VN5", [minus, (18.0, 42.0), (18.0, 50.0)], width=2.0)
    for k in range(6):
        b.via("VP5", (18.8, 13.0 + 2.2 * k), size=0.8, drill=0.4)
        b.via("VN5", (18.8, 46.0 + 2.2 * k), size=0.8, drill=0.4)
    b.zone("GND", "F.Cu", [(edge, edge), (STAGE_X0 - 0.8, edge), (STAGE_X0 - 0.8, 10.8), (12.6, 10.8), (12.6, 26.0), (edge, 26.0)])
    b.zone("GND", "F.Cu", [(edge, 44.4), (12.6, 44.4), (12.6, 59.2), (STAGE_X0 - 0.6, 59.2), (STAGE_X0 - 0.6, 63.5), (edge, 63.5)])
    for x, y in ((3.0, 12.0), (3.0, 16.0), (3.0, 20.0), (3.0, 24.0), (6.0, 24.0), (3.0, 46.5), (3.0, 50.5),
                 (3.0, 54.5), (3.0, 58.5), (6.0, 46.5), (3.0, 62.0), (8.0, 62.0), (13.0, 62.0)):  # fmt: skip
        b.via("GND", (x, y), size=0.8, drill=0.4)


def legends(b: Board) -> None:
    for n in range(1, p.CHANNELS + 1):
        x = stage_x(n)
        plus, minus = b.pad(f"J{n}01", "1"), b.pad(f"J{n}01", "2")
        b.legend("+", plus[0], 9.4, 1.2)
        b.legend("-", minus[0] - 2.0, 9.4, 1.2)
        b.legend("LOCK" if n == p.LOCK_CHANNEL else f"SHIM {n}", x + 8.25, 86.0 if n in (1, 9) else 85.0, 1.0)
    b.legend("+5V", 11.5, 31.2, 1.0)
    b.legend("GND", 15.5, 35.0, 1.0)
    b.legend("-5V", 11.5, 38.8, 1.0)
    b.legend("DISC IN 0-10 V", 64.0, 144.2, 0.9)
    b.legend("MOD OUT", 64.0, 130.2, 0.9)
    b.legend("GATE OUT", 76.0, 130.2, 0.9)
    b.legend("INTERLOCK", 68.5, 146.0, 0.9)
    b.legend("SOCKETS J1, J2 ON THE UNDERSIDE", 100.0, 110.5, 1.0)
    b.legend("NUCLEO-H753ZI BELOW: SET ITS JP2 TO 5V_EXT", 100.0, 162.5, 1.0)
