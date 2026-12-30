"""Resistance and inductance of the coils that the driver board drives.

The nine loads are the eight series-wound shim modes and the lock pair. Their
geometry comes from the design basis and from ``_pending_basis.yaml``. Every
turn is a circular filament; the self inductance of a loop of N turns uses
the round-bundle formula, and the mutual inductance of two loops is
Neumann's double integral. The integral is checked against Maxwell's closed
form for coaxial circles.

    python coil_loads.py            # writes coil_loads.json beside this file, about 2 s
    python coil_loads.py --check    # recomputes and compares, writes nothing

Evidence class of the results: model. Nothing has been wound or measured.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import yaml

from hwcheck import spec

HERE = Path(__file__).resolve().parent
OUT = HERE / "coil_loads.json"
MU0 = 4e-7 * math.pi
RHO_CU = 1.72e-8  # ohm m, copper at 20 degC (the value study S15 of the twin uses)
FILL = 0.6  # estimate: share of copper in the bundle of a random-wound coil
SEGMENTS = 180  # points on each circle of the Neumann integral


def pending() -> dict:
    return yaml.safe_load((HERE / "_pending_basis.yaml").read_text(encoding="utf-8"))


def ellip_ke(k2: float) -> tuple[float, float]:
    """Complete elliptic integrals K and E by the arithmetic-geometric mean."""
    a, b, c, total, power = 1.0, math.sqrt(1.0 - k2), math.sqrt(k2), 0.5 * k2, 1.0
    for _ in range(40):
        a, b, c = (a + b) / 2.0, math.sqrt(a * b), (a - b) / 2.0
        total += power * c * c
        power *= 2.0
        if c < 1e-17:
            break
    big_k = math.pi / (2.0 * a)
    return big_k, big_k * (1.0 - total)


def coaxial_mutual(r1: float, r2: float, d: float) -> float:
    """Maxwell's mutual inductance of two coaxial circles."""
    k2 = 4 * r1 * r2 / ((r1 + r2) ** 2 + d * d)
    big_k, big_e = ellip_ke(k2)
    k = math.sqrt(k2)
    return MU0 * math.sqrt(r1 * r2) * ((2 / k - k) * big_k - 2 / k * big_e)


def circle(centre, normal, radius) -> tuple[np.ndarray, np.ndarray]:
    """Points and line elements of a circle, right-handed about its normal."""
    n = np.asarray(normal, float)
    seed = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(seed, n)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    t = 2 * math.pi * (np.arange(SEGMENTS) + 0.5) / SEGMENTS
    points = np.asarray(centre, float) + radius * (np.outer(np.cos(t), u) + np.outer(np.sin(t), v))
    line = radius * 2 * math.pi / SEGMENTS * (np.outer(-np.sin(t), u) + np.outer(np.cos(t), v))
    return points, line


def neumann(a, b) -> float:
    """Mutual inductance of two circles, one turn each."""
    (pa, da), (pb, db) = a, b
    distance = np.linalg.norm(pa[:, None, :] - pb[None, :, :], axis=2)
    return float(MU0 / (4 * math.pi) * np.sum((da @ db.T) / distance))


def bundle_radius(turns: float, wire: float) -> float:
    return math.sqrt(turns * (math.pi * wire**2 / 4) / FILL / math.pi)


def self_inductance(turns: float, radius: float, wire: float) -> float:
    """A round bundle of ``turns`` turns: mu0 N^2 a (ln(8 a / b) - 7/4)."""
    if turns == 0:
        return 0.0
    return MU0 * turns**2 * radius * (math.log(8 * radius / bundle_radius(turns, wire)) - 1.75)


def shim_loads(p: dict) -> list[dict]:
    w = p["shim_coil_windings"]["value"]
    loops = []
    for z in w["radial_loop_levels_m"]:
        for k in range(w["radial_loop_azimuths"]):
            phi = 2 * math.pi * k / w["radial_loop_azimuths"]
            n = (math.cos(phi), math.sin(phi), 0.0)
            c = (w["former_radius_m"] * n[0], w["former_radius_m"] * n[1], z)
            loops.append((c, n, w["radial_loop_radius_m"]))
    for z in w["axial_loop_positions_m"]:
        loops.append(((0.0, 0.0, z), (0.0, 0.0, 1.0), w["axial_loop_radius_m"]))
    turns = np.array(w["turns"], float)
    wire = w["wire_diameter_m"]
    count = len(loops)
    circles = [circle(*loop) for loop in loops]
    mutual = np.zeros((count, count))
    for i in range(count):
        for j in range(i):
            mutual[i, j] = mutual[j, i] = neumann(circles[i], circles[j])
    area = math.pi * wire**2 / 4
    loads = []
    for mode in range(turns.shape[1]):
        n = turns[:, mode]
        length = sum(abs(n[i]) * 2 * math.pi * loops[i][2] for i in range(count))
        inductance = float(n @ mutual @ n) + sum(
            self_inductance(abs(n[i]), loops[i][2], wire) for i in range(count)
        )
        loads.append(
            {
                "channel": mode + 1,
                "turns_total": int(np.abs(n).sum()),
                "wire_length_m": length,
                "resistance_20C_ohm": RHO_CU * length / area,
                "inductance_H": inductance,
            }
        )
    return loads


def lock_load(p: dict, b) -> dict:
    turns, radius = p["lock_coil_turns_count"]["value"], p["lock_coil_radius_m"]["value"]
    wire = p["lock_coil_wire_diameter_m"]["value"]
    apart = 2 * p["lock_coil_position_m"]["value"]
    length = 2 * turns * 2 * math.pi * radius
    own = 2 * self_inductance(turns, radius, wire)
    return {
        "resistance_20C_ohm": RHO_CU * length / (math.pi * wire**2 / 4),
        "resistance_basis_ohm": b.value("lock_coil_resistance_ohm"),
        "inductance_H": own + 2 * turns**2 * coaxial_mutual(radius, radius, apart),
        "inductance_memo_H": p["lock_coil_inductance_H"]["value"],
    }


def compute() -> dict:
    p = pending()
    b = spec.load()
    exact = coaxial_mutual(0.045, 0.0115, 0.02)
    numeric = neumann(circle((0, 0, 0), (0, 0, 1), 0.045), circle((0, 0, 0.02), (0, 0, 1), 0.0115))
    # K and E of the arithmetic-geometric mean against plain quadrature.
    t = (np.arange(200000) + 0.5) / 200000 * math.pi / 2
    k2 = 0.8
    agm = ellip_ke(k2)
    quad = (
        float(np.mean(1 / np.sqrt(1 - k2 * np.sin(t) ** 2)) * math.pi / 2),
        float(np.mean(np.sqrt(1 - k2 * np.sin(t) ** 2)) * math.pi / 2),
    )
    return {
        "study": "loads of the driver board (resistance and inductance of the coils)",
        "evidence": "model",
        "command": "python pcb/maser-driver/coil_loads.py",
        "inputs": {"rho_cu_ohm_m": RHO_CU, "bundle_fill": FILL, "segments": SEGMENTS},
        "validation": {
            "neumann_against_maxwell_relative": numeric / exact - 1,
            "elliptic_integrals_against_quadrature_relative": max(
                abs(agm[i] / quad[i] - 1) for i in (0, 1)
            ),
        },
        "shim": shim_loads(p),
        "lock": lock_load(p, b),
    }


def rounded(node):
    if isinstance(node, float):
        return float(f"{node:.6g}")
    if isinstance(node, dict):
        return {k: rounded(v) for k, v in node.items()}
    if isinstance(node, list):
        return [rounded(v) for v in node]
    return node


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    result = rounded(compute())
    if check:
        old = json.loads(OUT.read_text(encoding="utf-8"))
        same = all(
            math.isclose(a["inductance_H"], c["inductance_H"], rel_tol=1e-4)
            and math.isclose(a["resistance_20C_ohm"], c["resistance_20C_ohm"], rel_tol=1e-4)
            for a, c in zip(
                [*old["shim"], old["lock"]], [*result["shim"], result["lock"]], strict=True
            )
        )
        print("same" if same else "different")
        return 0 if same else 1
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
