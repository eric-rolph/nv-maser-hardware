"""A grid router for the signal tracks of this board.

Two layers, tracks and vias on a grid of 0.25 mm, best path first (A*). A net
may push through the tracks of another one at a price; the other net is then
taken up and routed again. Everything that ``layout.py`` places is fixed. The
result depends on nothing but its input: no random numbers, no clock.

Clearances are kept with a small margin on the grid; the judge is KiCad's
rule check of the finished board, not this file.
"""

from __future__ import annotations

import heapq
import math

import numpy as np

GRID = 0.25
CLEARANCE = 0.2
VIA_SIZE, VIA_DRILL = 0.6, 0.3
MARGIN = 0.03
HOLE_GAP = 0.27
LAYERS = ("F.Cu", "B.Cu")
STRAIGHT, DIAGONAL, VIA_COST = 10, 14, 90
BACK_FACTOR = 1.4  # the back carries the ground plane: tracks there cost more
STEPS = [(1, 0, STRAIGHT), (-1, 0, STRAIGHT), (0, 1, STRAIGHT), (0, -1, STRAIGHT),
         (1, 1, DIAGONAL), (1, -1, DIAGONAL), (-1, 1, DIAGONAL), (-1, -1, DIAGONAL)]  # fmt: skip


def family(net: str) -> str:
    """The net that a job belongs to: ``GND#U101.3`` is one pad's way to ground, ``FLT#7`` one branch of FLT."""
    return net.partition("#")[0]


class Unroutable(RuntimeError):
    pass


def inside(points: np.ndarray, polygon) -> np.ndarray:
    """Which points lie inside a polygon."""
    x, y = points[..., 0], points[..., 1]
    result = np.zeros(x.shape, bool)
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        if y0 == y1:
            continue
        cross = (y0 > y) != (y1 > y)
        result ^= cross & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return result


class Router:
    def __init__(self, width: float, height: float, wide: dict[str, float]) -> None:
        self.nx, self.ny = round(width / GRID) + 1, round(height / GRID) + 1
        self.size = self.nx * self.ny
        self.wide = wide  # net -> track width, where it is not the default
        self.widths = sorted({0.25, *wide.values()})
        # How many foreign items forbid a cell: fixed ones and routed ones, per layer and width, and for vias.
        self.keys = [(layer, w) for layer in (0, 1) for w in self.widths] + ["via", "hole"]
        self.hard = {key: np.zeros(self.size, np.int16) for key in self.keys}
        self.soft = {key: np.zeros(self.size, np.int16) for key in self.keys}
        self.never = {key: np.zeros(self.size, bool) for key in self.keys}
        self.fixed_cells: dict[str, dict] = {}  # net -> key -> cells it forbids to others
        self.routed: dict[str, list] = {}  # job -> its tracks and vias
        self.states: dict[str, set[int]] = {}  # job -> the states of its path
        self.paths: dict[str, tuple[list[int], float]] = {}  # job -> its path and width
        self.routed_cells: dict[str, dict] = {}
        self.zone_cells: dict[tuple[str, int], np.ndarray] = {}
        self.branches = 0  # numbers the branches
        self.history = np.zeros((2, self.size), np.float32)
        gx, gy = np.meshgrid(np.arange(self.nx) * GRID, np.arange(self.ny) * GRID)
        self.points = np.stack([gx, gy], -1).reshape(-1, 2)

    # ---- geometry on the grid

    def near(self, a, z, reach: float, half=(0.0, 0.0)) -> np.ndarray:
        """Cells closer than ``reach`` to the segment a-z, or to a rectangle about a with ``half`` sides."""
        x0, x1 = min(a[0], z[0]) - half[0] - reach, max(a[0], z[0]) + half[0] + reach
        y0, y1 = min(a[1], z[1]) - half[1] - reach, max(a[1], z[1]) + half[1] + reach
        i0, i1 = max(0, math.ceil(x0 / GRID)), min(self.nx - 1, math.floor(x1 / GRID))
        j0, j1 = max(0, math.ceil(y0 / GRID)), min(self.ny - 1, math.floor(y1 / GRID))
        if i1 < i0 or j1 < j0:
            return np.zeros(0, np.int64)
        ii, jj = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
        px, py = ii * GRID, jj * GRID
        if half != (0.0, 0.0):
            dx = np.maximum(np.abs(px - a[0]) - half[0], 0.0)
            dy = np.maximum(np.abs(py - a[1]) - half[1], 0.0)
        else:
            vx, vy = z[0] - a[0], z[1] - a[1]
            length = vx * vx + vy * vy
            t = np.clip(((px - a[0]) * vx + (py - a[1]) * vy) / length, 0, 1) if length else 0.0
            dx, dy = px - (a[0] + t * vx), py - (a[1] + t * vy)
        hit = dx * dx + dy * dy < (reach - 1e-9) ** 2
        return (jj[hit] * self.nx + ii[hit]).astype(np.int64)

    def shadow(self, layers, a, z, radius: float, half=(0.0, 0.0)) -> dict:
        """The cells that a piece of copper forbids to other nets, for every kind of track and for vias."""
        cells = {}
        for layer in layers:
            for w in self.widths:
                cells[(layer, w)] = self.near(a, z, radius + w / 2 + CLEARANCE + MARGIN, half)
        cells["via"] = self.near(a, z, radius + VIA_SIZE / 2 + CLEARANCE + MARGIN, half)
        return cells

    @staticmethod
    def merge(target: dict, cells: dict) -> None:
        for key, found in cells.items():
            target.setdefault(key, []).append(found)

    # ---- fixed copper

    def fix(self, net: str, layers, a, z, radius: float, half=(0.0, 0.0)) -> None:
        cells = self.shadow(layers, a, z, radius, half)
        for key, found in cells.items():
            self.hard[key][found] += 1
        self.merge(self.fixed_cells.setdefault(net, {}), cells)

    def fix_zone(self, net: str, layer: int, polygon) -> None:
        """An area of copper of another net than ground: closed to every other net."""
        own = np.nonzero(inside(self.points, polygon))[0]
        self.zone_cells[(net, layer)] = np.concatenate([self.zone_cells.get((net, layer), own[:0]), own])
        cells: dict = {}
        for a, z in zip(polygon, polygon[1:] + polygon[:1], strict=True):
            self.merge(cells, self.shadow((layer,), a, z, 0.05))
        for key, parts in cells.items():
            found = np.unique(np.concatenate([*parts, own]))
            self.hard[key][found] += 1
            self.fixed_cells.setdefault(net, {}).setdefault(key, []).append(found)

    def forbid(self, a, z, radius: float, *, vias_only: bool = False, half=(0.0, 0.0)) -> None:
        """Closed to every net: the edge of the board, holes; for vias also pads and other holes."""
        for key in self.keys:
            if vias_only and key != "via":
                continue
            reach = radius + (0.0 if isinstance(key, str) else key[1] / 2)
            self.never[key][self.near(a, z, reach, half)] = True

    # ---- routing

    def _foreign(self, net: str, key) -> tuple[np.ndarray, np.ndarray]:
        hard, soft = self.hard[key].copy(), self.soft[key].copy()
        for store, field in ((self.fixed_cells, hard), (self.routed_cells, soft)):
            for name in store:
                if family(name) == family(net):
                    for found in store[name].get(key, []):
                        field[found] -= 1
        return (hard > 0) | self.never[key], soft > 0

    def terrain(self, net: str, push: float, w: float) -> tuple[list, list, list, list]:
        """What a track of a net meets: closed cells and prices, for tracks and for vias."""
        blocked, taxed = [], []
        for layer in (0, 1):
            hard, soft = self._foreign(net, (layer, w))
            blocked.append(hard)
            taxed.append(soft)
        via_hard, via_soft = self._foreign(net, "via")
        # Holes keep their distance from each other whatever their net.
        via_hard = via_hard | (self.soft["hole"] > 0)
        wall = np.concatenate(blocked)
        price = np.concatenate([t * push + h for t, h in zip(taxed, self.history, strict=True)])
        return wall.tolist(), price.tolist(), via_hard.tolist(), (via_soft * push).tolist()

    def search(self, terrain, starts: set[int], goals: set[int], limit: int = 1_500_000):
        """The cheapest way from a start to a goal; a state is layer * size + cell."""
        nx, size = self.nx, self.size
        wall, price, via_wall, via_price = terrain
        starts = {s for s in starts if not wall[s]}
        goals = {g for g in goals if not wall[g]}
        if not starts or not goals:
            return None
        gx = [g % size % nx for g in goals]
        gy = [g % size // nx for g in goals]
        x0, x1, y0, y1 = min(gx), max(gx), min(gy), max(gy)

        def rest(cell: int) -> float:
            i, j = cell % nx, cell // nx
            dx = x0 - i if i < x0 else i - x1 if i > x1 else 0
            dy = y0 - j if j < y0 else j - y1 if j > y1 else 0
            return STRAIGHT * (dx + dy) - (2 * STRAIGHT - DIAGONAL) * min(dx, dy)

        best = {s: 0.0 for s in starts}
        came: dict[int, int] = {}
        heap = [(rest(s % size), s) for s in sorted(starts)]
        heapq.heapify(heap)
        done = set()
        ny = self.ny
        while heap:
            _, state = heapq.heappop(heap)
            if state in done:
                continue
            done.add(state)
            if state in goals:
                path = [state]
                while path[-1] in came:
                    path.append(came[path[-1]])
                return path[::-1]
            if len(done) > limit:
                break
            layer, cell = divmod(state, size)
            i, j = cell % nx, cell // nx
            here = best[state]
            factor = BACK_FACTOR if layer else 1.0
            for di, dj, cost in STEPS:
                a, c = i + di, j + dj
                if not (0 <= a < nx and 0 <= c < ny):
                    continue
                nxt = layer * size + c * nx + a
                if wall[nxt]:
                    continue
                total = here + cost * factor + price[nxt]
                if total < best.get(nxt, 1e18):
                    best[nxt] = total
                    came[nxt] = state
                    heapq.heappush(heap, (total + rest(nxt % size), nxt))
            other = (1 - layer) * size + cell
            if not via_wall[cell] and not wall[other]:
                total = here + VIA_COST + via_price[cell]
                if total < best.get(other, 1e18):
                    best[other] = total
                    came[other] = state
                    heapq.heappush(heap, (total + rest(cell), other))
        return None

    def commit(self, net: str, path: list[int], w: float) -> set[str]:
        """Lay the path; returns the nets whose tracks it runs into."""
        pieces = [(*piece, w) if piece[0] == "track" else piece for piece in self.pieces(path)]
        cells: dict = {}
        for kind, *data in pieces:
            if kind == "via":
                self.merge(cells, self.shadow((0, 1), data[0], data[0], VIA_SIZE / 2))
                self.merge(cells, {"hole": self.near(data[0], data[0], VIA_DRILL + HOLE_GAP)})
            else:
                layer, points, _ = data
                for a, z in zip(points, points[1:], strict=False):
                    self.merge(cells, self.shadow((layer,), a, z, w / 2))
        used = {(0, w): [], (1, w): [], "via": []}
        previous = None
        for state in path:
            layer, cell = divmod(state, self.size)
            used[(layer, w)].append(cell)
            if previous is not None and previous // self.size != layer:
                used["via"].append(cell)
            previous = state
        hit = set()
        for other, store in self.routed_cells.items():
            if family(other) == family(net):
                continue
            for key, mine in used.items():
                rows = min(mine, default=0), max(mine, default=-1)
                close = (f for f in store.get(key, []) if len(f) and f[0] <= rows[1] and f[-1] >= rows[0])
                if mine and any(not set(mine).isdisjoint(found.tolist()) for found in close):
                    hit.add(other)
                    break
        for key, parts in cells.items():
            for found in parts:
                self.soft[key][found] += 1
            self.routed_cells.setdefault(net, {}).setdefault(key, []).extend(parts)
        self.routed.setdefault(net, []).extend(pieces)
        self.states[net] = set(path)
        self.paths[net] = (list(path), w)
        return hit

    def rip(self, net: str) -> None:
        for key, parts in self.routed_cells.pop(net, {}).items():
            for found in parts:
                self.soft[key][found] -= 1
        self.routed.pop(net, None)
        self.states.pop(net, None)
        self.paths.pop(net, None)

    def pieces(self, path: list[int]) -> list:
        """The path as straight tracks and vias."""

        def place(state: int):
            cell = state % self.size
            return (round(cell % self.nx * GRID, 2), round(cell // self.nx * GRID, 2))

        out, run = [], [path[0]]
        for state in path[1:]:
            if state // self.size != run[-1] // self.size:
                if len(run) > 1:
                    out.append(("track", run[0] // self.size, self.straight([place(s) for s in run])))
                out.append(("via", place(state)))
                run = [state]
            else:
                run.append(state)
        if len(run) > 1:
            out.append(("track", run[0] // self.size, self.straight([place(s) for s in run])))
        return out

    @staticmethod
    def straight(points: list) -> list:
        kept = [points[0]]
        for a, b, c in zip(points, points[1:], points[2:], strict=False):
            if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
                kept.append(b)
        return [*kept, points[-1]]
