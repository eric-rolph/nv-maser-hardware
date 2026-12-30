"""Routes the signals of the driver board and writes ``routes.json``.

    python route_board.py        # one to a few minutes

``generate_board.py`` lays the tracks of ``routes.json``. The file holds a
fingerprint of the placement and of the nets; when either changes, the
generator refuses the old routes and this script has to run again.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from pathlib import Path

import layout
import numpy as np
from router import CLEARANCE, GRID, LAYERS, VIA_DRILL, VIA_SIZE, Router, Unroutable, family, inside

OUT = Path(__file__).resolve().parent / "routes.json"
WIDE = {"VP5": 0.5, "VN5": 0.5, "V5_NUCLEO": 0.5}
NARROW = 0.25
POWER_ZONES = ("VP5", "VN5")

BRIDGE_PRICE = 100.0


def fingerprint(b) -> str:
    """Of everything the routes rest on: places, pads, nets, fixed copper and outline."""
    c = b.circuit
    state = {
        "places": sorted((ref, *place) for ref, place in b.places.items()),
        "pads": sorted((f.name, [(q.number, q.x, q.y, q.width, q.height, q.drill) for q in f.pads]) for f in c.footprints()),
        "nets": sorted((net, sorted(pins)) for net, pins in c.nets.items()),
        "tracks": b.tracks, "vias": b.vias, "zones": b.zones, "outline": b.outline, "holes": b.holes,
    }  # fmt: skip
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def pads(b):
    """Every pad: ``(ref, number, net, centre, half width, half height, pad)`` as it lies on the board."""
    c = b.circuit
    of = {pin: net for net, pins in c.nets.items() for pin in pins}
    for ref in sorted(b.places):
        x, y, turn = b.places[ref]
        rad = math.radians(turn)
        cos, sin = round(math.cos(rad)), round(math.sin(rad))
        for pad in c.parts[ref].footprint.pads:
            centre = (x + pad.x * cos + pad.y * sin, y - pad.x * sin + pad.y * cos)
            hw, hh = pad.width / 2, pad.height / 2
            if sin:
                hw, hh = hh, hw
            yield ref, pad.number, of.get((ref, pad.number)), centre, hw, hh, pad


def prepare(b) -> tuple[Router, dict[str, list]]:
    r = Router(b.width, b.height, WIDE)
    pins: dict[str, list] = {}
    for ref, number, net, at, hw, hh, pad in pads(b):
        drill = pad.drill
        name = net or f"open {ref}.{number}"
        r.fix(name, (0, 1) if drill else (0,), at, at, 0.0, (hw, hh))
        # A via neither lies in a pad nor near another hole.
        r.forbid(at, at, VIA_SIZE / 2 + 0.05, vias_only=True, half=(hw, hh))
        if net:
            i = np.arange(math.ceil((at[0] - hw) / GRID - 1e-6), math.floor((at[0] + hw) / GRID + 1e-6) + 1)
            j = np.arange(math.ceil((at[1] - hh) / GRID - 1e-6), math.floor((at[1] + hh) / GRID + 1e-6) + 1)
            # Only grid points well inside the copper: the corners of a round pad are bare.
            corner = min(hw, hh) * {"circle": 1.0, "oval": 1.0, "roundrect": 0.5}.get(pad.shape, 0.0)
            cells = {
                int(y * r.nx + x)
                for x in i
                for y in j
                if math.hypot(max(abs(x * GRID - at[0]) - hw + corner, 0), max(abs(y * GRID - at[1]) - hh + corner, 0))
                <= max(corner - 0.05, 1e-6)
            }
            if not cells:
                raise Unroutable(f"no grid point in pad {number} of {ref}")
            states = cells | {cell + r.size for cell in cells} if drill else cells
            pins.setdefault(net, []).append((f"{ref}.{number}", at, states, bool(drill)))
    for net, layer, width, points in b.tracks:
        for a, z in zip(points, points[1:], strict=False):
            r.fix(net, (LAYERS.index(layer),), a, z, width / 2)
    for net, at, size, drill in b.vias:
        r.fix(net, (0, 1), at, at, size / 2)
        r.forbid(at, at, (drill + VIA_DRILL) / 2 + 0.25, vias_only=True)
    for net, layer, polygon in b.zones:
        if net in POWER_ZONES:
            r.fix_zone(net, LAYERS.index(layer), polygon)
    for a, z in zip(b.outline, b.outline[1:] + b.outline[:1], strict=True):
        r.forbid(a, z, 0.55 + VIA_SIZE / 2)
    for x, y, d in b.holes:
        r.forbid((x, y), (x, y), d / 2 + 2.0)
    outside = ~inside(r.points, b.outline)
    for key in r.keys:
        r.never[key] |= outside
    return r, pins


def ground_stub(r: Router, job: str, states: set[int], plane: np.ndarray, push: float) -> set[str]:
    """Join one surface pad of ground to the plane on the back by a via of its own beside it."""
    cells = [s % r.size for s in states]
    i, j = [c % r.nx for c in cells], [c // r.nx for c in cells]
    hard, _ = r._foreign("GND", (1, 0.25))
    terrain = r.terrain(job, push, NARROW)
    for reach in (6, 12, 24):
        box = [
            y * r.nx + x
            for x in range(max(0, min(i) - reach), min(r.nx, max(i) + reach + 1))
            for y in range(max(0, min(j) - reach), min(r.ny, max(j) + reach + 1))
        ]
        goals = {r.size + c for c in box if plane[c] and not hard[c]}
        path = r.search(terrain, states, goals) if goals else None
        if path:
            return r.commit(job, path, NARROW)
    raise Unroutable(f"no way to the ground plane for {job}")


class Job:
    """What the passes of the router share: the board, the pads by net, the ground plane."""

    def __init__(self, b, log=print) -> None:
        self.b, self.log = b, log
        self.r, self.pins = prepare(b)
        polygon = next(polygon for net, layer, polygon in b.zones if net == "GND" and layer == "B.Cu")
        self.plane = inside(self.r.points, polygon)
        self.stubs = {f"GND#{name}": states for name, _, states, through in self.pins["GND"] if not through}
        self.tries: dict[str, int] = {}
        self.count = 0

    def span(self, job: str) -> float:
        if job in self.stubs:
            return 0.0
        xs = [at[0] for _, at, *_ in self.pins[job]]
        ys = [at[1] for _, at, *_ in self.pins[job]]
        return max(xs) - min(xs) + max(ys) - min(ys)

    def everything(self) -> list[str]:
        """The way of every ground pad to the plane, then every net, the short ones first."""
        jobs = [*self.stubs, *(n for n in self.pins if n != "GND" and len(self.pins[n]) > 1)]
        return sorted(jobs, key=lambda n: (self.span(n), n))

    def take_up(self, ripped: set[str], queue: list[str]) -> None:
        for other in sorted(ripped):
            self.r.rip(other)
            again = other if other in self.stubs else family(other)
            if again != "GND" and again not in queue:
                queue.append(again)

    def settle(self, queue: list[str]) -> None:
        """Route until nobody is in anybody's way."""
        r = self.r
        while queue:
            job = queue.pop(0)
            if job in self.stubs:
                r.rip(job)
            self.tries[job] = self.tries.get(job, 0) + 1
            if self.tries[job] > 80:
                raise Unroutable(f"{job} does not settle")
            push = 40.0 * self.tries[job]
            if job in self.stubs:
                ripped = ground_stub(r, job, self.stubs[job], self.plane, push)
            else:
                ripped = connect(r, job, self.pins[job], push)
            self.take_up(ripped, queue)
            self.count += 1
            if self.count % 25 == 0:
                busy = sorted(self.tries, key=lambda n: (-self.tries[n], n))[:6]
                self.log(f"{self.count} routed, {len(queue)} to go; most often: " + ", ".join(f"{n} {self.tries[n]}" for n in busy))

    def finish(self) -> Router:
        """Trim the ends and join the ground areas; a bridge may take up a signal, which is routed again."""
        for turn in range(40):
            prune(self.r, self.pins)
            for job in [job for job in self.r.paths if job.startswith("GND#stitch")]:
                self.r.rip(job)
            queue: list[str] = []
            self.take_up(stitch(self.r, self.b, self.pins, turn), queue)
            if not queue:
                return self.r
            self.tries.clear()
            self.log(f"a bridge of the ground area takes up {', '.join(queue)}")
            self.settle(queue)
        raise Unroutable("the ground area does not settle")


def route(b, log=print) -> Router:
    job = Job(b, log)
    job.settle(job.everything())
    return job.finish()


def prune(r: Router, pins: dict[str, list]) -> None:
    """Cut ends of branches back to where they still join a pad, an area or another branch."""
    for net in sorted({family(job) for job in r.paths} - {"GND"}):
        held = set().union(*fixed_groups(r, net, pins[net]))
        for layer in (0, 1):
            cells = r.zone_cells.get((net, layer))
            if cells is not None:
                held.update((layer * r.size + cells).tolist())
        users = Counter(s for job in r.paths if family(job) == net for s in r.states[job])
        changed = True
        while changed:
            changed = False
            for job in sorted(job for job in r.paths if family(job) == net):
                path, width = r.paths[job]
                first, last = 0, len(path)
                while first < last and path[first] not in held and users[path[first]] < 2:
                    first += 1
                while last > first and path[last - 1] not in held and users[path[last - 1]] < 2:
                    last -= 1
                if last - first < len(path):
                    users.subtract(r.states[job])
                    r.rip(job)
                    if last - first > 1:
                        r.commit(job, path[first:last], width)
                        users.update(r.states[job])
                    changed = True


def stitch(r: Router, b, pins: dict[str, list], turn: int) -> set[str]:
    """Join the pieces into which tracks cut the ground areas, by vias where two layers overlap.

    A piece that no via reaches gets a track; returns the jobs that this track ran into.
    """
    parent: list[int] = []

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    label = np.full(2 * r.size, -1, np.int64)
    sizes: list[int] = []
    for layer in (0, 1):
        area = np.zeros(r.size, bool)
        for net, name, polygon in b.zones:
            if net == "GND" and LAYERS.index(name) == layer:
                area |= inside(r.points, polygon)
        hard, soft = r._foreign("GND", (layer, NARROW))
        free = (area & ~hard & ~soft).tolist()
        for seed in range(r.size):
            if not free[seed] or label[layer * r.size + seed] >= 0:
                continue
            number, stack = len(parent), [seed]
            parent.append(number)
            label[layer * r.size + seed] = number
            count = 0
            while stack:
                cell = stack.pop()
                count += 1
                x = cell % r.nx
                for step, legal in ((1, x < r.nx - 1), (-1, x > 0), (r.nx, True), (-r.nx, True)):
                    n = cell + step
                    if legal and 0 <= n < r.size and free[n] and label[layer * r.size + n] < 0:
                        label[layer * r.size + n] = number
                        stack.append(n)
            sizes.append(count)

    def join(states) -> None:
        found = sorted({int(label[s]) for s in states if label[s] >= 0})
        for other in found[1:]:
            parent[find(other)] = find(found[0])

    needed: set[int] = set()
    items = [set(p[2]) for p in pins["GND"]]
    items += [set(path) for job, (path, _) in r.paths.items() if family(job) == "GND"]
    for net, at, size, _ in b.vias:
        if net == "GND":
            cells = r.near(at, at, size / 2)
            items.append({int(c) + layer * r.size for c in cells for layer in (0, 1)})
    for states in items:
        join(states)
        needed |= {int(label[s]) for s in states if label[s] >= 0}
    hard, soft = r._foreign("GND", "via")
    count = 0
    for cell in range(r.size):
        front, back = int(label[cell]), int(label[r.size + cell])
        if front < 0 or back < 0 or find(front) == find(back) or hard[cell] or soft[cell] or r.soft["hole"][cell] > 0:
            continue
        if min(sizes[front], sizes[back]) < 60 and not {front, back} & needed:
            continue
        count += 1
        r.commit(f"GND#stitch{count}", [cell, r.size + cell], NARROW)
        join([cell, r.size + cell])
        needed |= {front, back}
    # A piece that no via can reach gets a track.
    ripped: set[str] = set()
    terrain = None
    while True:
        roots = np.array([find(n) for n in range(len(parent))])
        wanted = sorted({int(roots[n]) for n in needed})
        if len(wanted) < 2:
            return ripped
        area = np.bincount(roots, weights=np.array(sizes), minlength=len(parent))
        trunk = max(wanted, key=lambda n: (area[n], -n))
        piece = min((n for n in wanted if n != trunk), key=lambda n: (area[n], n))
        owner = np.where(label >= 0, roots[label], -1)
        start = np.nonzero(owner == piece)[0]
        cells = start % r.size
        x, y = cells % r.nx, cells // r.nx
        goals = np.nonzero(owner == trunk)[0]
        gx, gy = goals % r.size % r.nx, goals % r.size // r.nx
        path = None
        for reach in (24, 96, 1000):
            close = (gx >= x.min() - reach) & (gx <= x.max() + reach) & (gy >= y.min() - reach) & (gy <= y.max() + reach)
            if not close.any():
                continue
            terrain = terrain or r.terrain("GND", 3000.0, NARROW)
            path = r.search(terrain, set(start.tolist()), set(goals[close].tolist()))
            if path:
                break
        if not path:
            raise Unroutable("a piece of the ground area cannot be joined")
        count += 1
        name = f"GND#bridge{turn}.{count}"
        ripped |= r.commit(name, path, NARROW)
        # The signals that come back find the bridge dear, and more so with every turn.
        for layer in (0, 1):
            for cells in r.routed_cells[name][(layer, NARROW)]:
                r.history[layer][cells] += BRIDGE_PRICE
        join(path)
        parent[find(int(label[path[0]]))] = find(int(label[path[-1]]))


def connect(r: Router, net: str, pins: list, push: float) -> set[str]:
    """Join all pads of a net into one, keeping the branches that still stand; returns the jobs in the way."""
    area: set[int] = set()
    for layer in (0, 1):
        cells = r.zone_cells.get((net, layer))
        if cells is not None:
            area |= {layer * r.size + int(c) for c in cells}
    groups = fixed_groups(r, net, pins)
    if area:
        groups.append(area)
    # Branches of an earlier pass that nobody took up join what they touch; one that leads nowhere goes.
    standing = sorted(job for job in r.states if family(job) == net)
    changed = True
    while changed:
        changed = False
        for job in list(standing):
            touching = [g for g in groups if g & r.states[job]]
            if touching:
                merged = r.states[job].union(*touching)
                groups = [g for g in groups if not any(g is t for t in touching)] + [merged]
                standing.remove(job)
                changed = True
    for job in standing:
        r.rip(job)
    ripped: set[str] = set()
    terrains: dict[float, tuple] = {}
    while len(groups) > 1:

        def corner(group: set[int]) -> tuple[int, int]:
            cell = min(group) % r.size
            return cell % r.nx, cell // r.nx

        trunk = max(groups, key=lambda g: (len(g), -min(g)))
        thin = sorted(trunk)[:: max(1, len(trunk) // 400)]
        places = [(s % r.size % r.nx, s % r.size // r.nx) for s in thin]

        def distance(group: set[int]) -> int:
            x, y = corner(group)
            return min(abs(x - i) + abs(y - j) for i, j in places)

        target = min((g for g in groups if g is not trunk), key=lambda g: (distance(g), min(g)))
        # From the pad to the trunk: the search is short and the trunk is large.
        # A wide net narrows on the branch to a pin that stands too close to its neighbours.
        for width in sorted({WIDE.get(net, NARROW), NARROW}, reverse=True):
            if width not in terrains:
                terrains[width] = r.terrain(net, push, width)
            path = r.search(terrains[width], target, trunk)
            if path:
                break
        else:
            raise Unroutable(f"no way for {net}")
        r.branches += 1
        ripped |= r.commit(f"{net}#{r.branches}", path, width)
        for state in path:
            r.history[state // r.size][state % r.size] += 3.0
        groups = [g for g in groups if g is not target and g is not trunk] + [trunk | target | set(path)]
    return ripped


FIXED: dict[str, list] = {}


def fixed_groups(r: Router, net: str, pins: list) -> list[set[int]]:
    """The pads of a net as groups that the tracks of ``layout.py`` already join."""
    groups = [set(p[2]) for p in pins]
    for layer, cells in FIXED.get(net, []):
        states = {layer * r.size + int(c) for c in cells}
        touching = [g for g in groups if g & states]
        if touching:
            merged = set().union(states, *touching)
            groups = [g for g in groups if g not in touching] + [merged]
    return groups


def main() -> None:
    start = time.monotonic()
    b = layout.build()
    r0 = Router(b.width, b.height, WIDE)
    FIXED.clear()
    for net, layer, width, points in b.tracks:
        if net in POWER_ZONES or net == "GND":
            continue
        cells = np.concatenate([r0.near(a, z, width / 2) for a, z in zip(points, points[1:], strict=False)])
        FIXED.setdefault(net, []).append((LAYERS.index(layer), np.unique(cells)))
    r = route(b)
    save(b, r)
    print(f"{time.monotonic() - start:.0f} s")


def save(b, r: Router) -> None:
    merged: dict[str, list] = {}
    for job, items in sorted(r.routed.items()):
        merged.setdefault(family(job), []).extend(items)
    routes = {
        net: {
            "tracks": [[LAYERS[item[1]], item[3], [list(q) for q in item[2]]] for item in items if item[0] == "track"],
            "vias": sorted({tuple(data[0]) for kind, *data in items if kind == "via"}),
        }
        for net, items in sorted(merged.items())
    }  # fmt: skip
    record = {
        "written_by": "route_board.py",
        "fingerprint": fingerprint(b),
        "clearance_mm": CLEARANCE,
        "via_mm": [VIA_SIZE, VIA_DRILL],
        "routes": routes,
    }
    lines = ["{"]
    for key, value in record.items():
        if key == "routes":
            continue
        lines.append(f" {json.dumps(key)}: {json.dumps(value)},")
    lines.append(' "routes": {')
    lines.append(",\n".join(f"  {json.dumps(net)}: {json.dumps(value)}" for net, value in routes.items()))
    lines.append(" }\n}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    length = sum(math.dist(a, z) for v in routes.values() for _, _, pts in v["tracks"] for a, z in zip(pts, pts[1:], strict=False))
    print(f"{len(routes)} nets, {length / 1000:.1f} m of track, {sum(len(v['vias']) for v in routes.values())} vias")


if __name__ == "__main__":
    main()
