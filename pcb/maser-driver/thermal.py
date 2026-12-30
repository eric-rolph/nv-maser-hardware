"""Temperatures of the driver board with its outputs at their limits.

The board is a thin sheet: heat enters at the tabs of the output transistors
and at the resistors, spreads in the copper and in the laminate, and leaves
through both faces to the air. The sheet is solved by finite differences on
a square grid, steady state, one temperature through the thickness.

    python thermal.py            # writes thermal_results.json, about 10 s
    python thermal.py --check    # recomputes and compares

What is assumed (evidence class: estimate unless noted):

* heat transfer of 10 W/m2K per face in still air and 25 W/m2K with the air
  of the module's fan along the board, radiation included;
* the copper that ``layout.py`` draws: the bands and the ground plane on the
  back, the heat spreaders on the front, 70 um each (the board is ordered with
  2 oz copper), no credit for tracks;
* the case of a transistor is at the temperature of its tab's copper, with
  the largest junction-to-case resistance of its data sheet (6.25 K/W).

The solver is checked against the closed form of a rod with a heat loss
along its length and against the balance of the heat that enters and leaves.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import layout
import numpy as np
import params as p
from router import inside

HERE = Path(__file__).resolve().parent
OUT = HERE / "thermal_results.json"
K_COPPER, K_LAMINATE = 385.0, 0.3  # W/m K
COPPER_M, BOARD_M = 70e-6, 1.6e-3
CELL_M = 0.5e-3
JUNCTION_TO_CASE = 6.25  # MJD44H11 and MJD45H11, data sheet, largest value
JUNCTION_MAX_C = 150.0
FACES = {"still air": 10.0, "moving air": 25.0}
AIR_C = 40.0  # estimate: air inside the chassis of the module


def solve(conductance: np.ndarray, loss: float, heat: np.ndarray, *, tolerance: float = 1e-6) -> np.ndarray:
    """Rise above the air: div(G grad T) - loss T + heat = 0, by conjugate gradients.

    ``conductance`` is sheet conductance per cell (W/K), zero outside the board;
    ``loss`` is W/K per cell inside it; ``heat`` is W per cell.
    """
    g = conductance
    east = np.where((g[:, :-1] > 0) & (g[:, 1:] > 0), 2 * g[:, :-1] * g[:, 1:] / np.maximum(g[:, :-1] + g[:, 1:], 1e-30), 0)
    south = np.where((g[:-1] > 0) & (g[1:] > 0), 2 * g[:-1] * g[1:] / np.maximum(g[:-1] + g[1:], 1e-30), 0)
    mask = g > 0

    def apply(t):
        out = loss * t * mask
        flow = east * (t[:, :-1] - t[:, 1:])
        out[:, :-1] += flow
        out[:, 1:] -= flow
        flow = south * (t[:-1] - t[1:])
        out[:-1] += flow
        out[1:] -= flow
        return out

    diagonal = loss * mask.astype(float)
    diagonal[:, :-1] += east
    diagonal[:, 1:] += east
    diagonal[:-1] += south
    diagonal[1:] += south
    diagonal[~mask] = 1.0
    t = np.zeros_like(heat)
    r = heat * mask
    z = r / diagonal
    d, rz, first = z.copy(), float((r * z).sum()), float(np.abs(r).sum())
    for _ in range(20000):
        a = apply(d)
        step = rz / float((d * a).sum())
        t += step * d
        r -= step * a
        if float(np.abs(r).sum()) < tolerance * first:
            break
        z = r / diagonal
        new = float((r * z).sum())
        d = z + new / rz * d
        rz = new
    return t


def rod_check() -> float:
    """A strip heated at one end: rise at that end against P / (sqrt(h p k A) tanh(m L))."""
    cells, sheet, loss = 1500, 0.02, 2e-7
    heat = np.zeros((3, cells))
    heat[:, 0] = 1.0 / 3
    t = solve(np.full((3, cells), sheet), loss, heat, tolerance=1e-10)
    # per strip of three cells: conductance 3 G per cell of length, loss 3 loss per cell
    m = math.sqrt(loss / sheet)
    exact = 1.0 / (3 * sheet * m * math.tanh(m * cells))
    return float(t[1, 0] / exact - 1)


def sheet(board) -> tuple[np.ndarray, np.ndarray, float]:
    nx, ny = round(board.width * 1e-3 / CELL_M), round(board.height * 1e-3 / CELL_M)
    x = (np.arange(nx) + 0.5) * CELL_M * 1e3
    y = (np.arange(ny) + 0.5) * CELL_M * 1e3
    points = np.stack(np.meshgrid(x, y), -1)
    on = inside(points, board.outline)
    layers = {"F.Cu": np.zeros(on.shape, bool), "B.Cu": np.zeros(on.shape, bool)}
    for net, layer, polygon in board.zones:
        # The ground area on the front is broken up by parts and tracks: no credit for it.
        if layer == "B.Cu" or net != "GND":
            layers[layer] |= inside(points, polygon)
    copper = layers["F.Cu"].astype(float) + layers["B.Cu"]
    g = (K_COPPER * COPPER_M * copper + K_LAMINATE * BOARD_M) * on
    return g, on, CELL_M**2


def deposit(shape, at, half, watts) -> np.ndarray:
    """``watts`` spread evenly over a rectangle about ``at`` (mm)."""
    heat = np.zeros(shape)
    s = CELL_M * 1e3
    i0, i1 = round((at[0] - half[0]) / s), round((at[0] + half[0]) / s)
    j0, j1 = round((at[1] - half[1]) / s), round((at[1] + half[1]) / s)
    heat[j0:j1, i0:i1] = watts / ((j1 - j0) * (i1 - i0))
    return heat


def channel_heat(n: int, amps: float) -> tuple[float, float, float]:
    """Heat of the conducting transistor, of its emitter resistor and of the sense resistor (W)."""
    s = p.stage(n)
    ohm = p.load(n)[0]
    out = abs(amps) * (ohm + p.CABLE_OHM + s.r_sense + s.r_emitter)
    return abs(amps) * (p.RAIL_V - out), amps**2 * s.r_emitter, amps**2 * s.r_sense


# Share of the rated current of every channel, with its sign.
CASES = {
    "all channels at their limits, all positive": [1.0] * 9,
    "all channels at their limits, signs alternating": [1.0, -1.0] * 4 + [1.0],
    "shims at 0.4 of their limit, lock at half": [0.4, -0.4] * 4 + [0.5],
}


def compute() -> dict:
    board = layout.build()
    g, on, area = sheet(board)
    results = []
    for case, shares in CASES.items():
        heat = np.zeros(g.shape)
        tabs = {}
        for n in range(1, p.CHANNELS + 1):
            sign = shares[n - 1]
            device, emitter, sense = channel_heat(n, sign * p.rated_current(n))
            # A positive current of the coil is carried by the PNP transistor (see circuit.py).
            ref = f"Q{n}02" if sign > 0 else f"Q{n}01"
            tab = board.pad(ref, "2")
            tabs[n] = (tab, device)
            heat += deposit(g.shape, tab, (2.9, 3.2), device)
            x, y, _ = board.places[f"R{n}09" if sign > 0 else f"R{n}08"]
            heat += deposit(g.shape, (x, y), (2.5, 1.5), emitter)
            x, y, _ = board.places[f"R{n}10"]
            heat += deposit(g.shape, (x, y), (3.0, 1.5), sense)
        for air, h in FACES.items():
            t = solve(g, 2 * h * area, heat)
            balance = float((2 * h * area * t * on).sum() / heat.sum() - 1)
            s = CELL_M * 1e3
            junction = {}
            for n, (tab, device) in tabs.items():
                i, j = int(tab[0] / s), int(tab[1] / s)
                junction[n] = AIR_C + float(t[j, i]) + device * JUNCTION_TO_CASE
            results.append({
                "case": case, "air": air, "heat_W": float(heat.sum()), "heat_balance_error": balance,
                "board_max_C": AIR_C + float(t.max()), "board_mean_rise_K": float(t[on].mean()),
                "junction_max_C": max(junction.values()), "junction_lock_C": junction[p.LOCK_CHANNEL],
            })  # fmt: skip
    return {
        "study": "temperatures of the driver board at full output",
        "evidence": "model with estimated heat transfer coefficients",
        "command": "python pcb/maser-driver/thermal.py",
        "inputs": {"air_C": AIR_C, "faces_W_per_m2K": FACES, "copper_m": COPPER_M, "cell_m": CELL_M,
                   "junction_to_case_K_per_W": JUNCTION_TO_CASE},
        "validation": {"rod_against_closed_form_relative": rod_check()},
        "results": results,
    }  # fmt: skip


def rounded(node):
    if isinstance(node, float):
        return float(f"{node:.4g}")
    if isinstance(node, dict):
        return {k: rounded(v) for k, v in node.items()}
    return [rounded(v) for v in node] if isinstance(node, list) else node


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    result = rounded(compute())
    if check:
        old = json.loads(OUT.read_text(encoding="utf-8"))
        same = all(abs(a["junction_max_C"] - c["junction_max_C"]) < 0.5 for a, c in zip(old["results"], result["results"], strict=True))
        print("same" if same else "different")
        return 0 if same else 1
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
