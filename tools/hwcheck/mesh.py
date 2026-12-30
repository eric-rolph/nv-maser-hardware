"""Mesh analysis of a rendered model: bodies, sealed voids, volume, size.

A closed, consistently wound triangle mesh splits into *shells* (connected
surfaces). A shell with positive signed volume bounds a body; a shell with
negative signed volume bounds a cavity that is sealed inside a body, because a
cavity that reached the outside would be part of the outer surface instead.
That is the whole test for "printable without sealed cavities", and it does
not depend on how the renderer happened to triangulate the faces.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np

# A shell smaller than this (mm^3) is treated as degenerate, not as a body.
_VOLUME_EPS_MM3 = 1e-6


class MeshError(ValueError):
    """The file holds no usable triangle mesh."""


@dataclasses.dataclass(frozen=True)
class Shell:
    signed_volume_mm3: float
    faces: int
    bbox_min: tuple[float, float, float]
    bbox_max: tuple[float, float, float]


@dataclasses.dataclass(frozen=True)
class MeshReport:
    faces: int
    vertices: int
    watertight: bool
    winding_consistent: bool
    shells: tuple[Shell, ...]
    volume_mm3: float
    bbox_min: tuple[float, float, float]
    bbox_max: tuple[float, float, float]

    @property
    def bodies(self) -> int:
        return sum(1 for s in self.shells if s.signed_volume_mm3 > _VOLUME_EPS_MM3)

    @property
    def enclosed_voids(self) -> int:
        return sum(1 for s in self.shells if s.signed_volume_mm3 < -_VOLUME_EPS_MM3)

    @property
    def degenerate_shells(self) -> int:
        return sum(1 for s in self.shells if abs(s.signed_volume_mm3) <= _VOLUME_EPS_MM3)

    @property
    def size_mm(self) -> tuple[float, float, float]:
        return tuple(float(hi - lo) for lo, hi in zip(self.bbox_min, self.bbox_max, strict=True))

    @property
    def volume_cm3(self) -> float:
        return self.volume_mm3 / 1000.0

    def mass_g(self, density_g_cm3: float) -> float:
        return self.volume_cm3 * density_g_cm3

    def void_volumes_cm3(self) -> list[float]:
        return sorted(
            -s.signed_volume_mm3 / 1000.0
            for s in self.shells
            if s.signed_volume_mm3 < -_VOLUME_EPS_MM3
        )

    def body_volumes_cm3(self) -> list[float]:
        return sorted(
            s.signed_volume_mm3 / 1000.0
            for s in self.shells
            if s.signed_volume_mm3 > _VOLUME_EPS_MM3
        )

    def summary(self) -> dict:
        return {
            "faces": self.faces,
            "watertight": self.watertight,
            "bodies": self.bodies,
            "enclosed_voids": self.enclosed_voids,
            "volume_cm3": round(self.volume_cm3, 4),
            "size_mm": [round(v, 4) for v in self.size_mm],
        }


def load(path: Path):
    """Load an STL file as one welded triangle mesh."""
    import trimesh

    try:
        mesh = trimesh.load_mesh(str(path), process=True)
    except Exception as exc:  # noqa: BLE001 - trimesh raises many types
        raise MeshError(f"cannot read {path.name}: {exc}") from exc
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise MeshError(f"{path.name} holds no triangles")
    return mesh


def _shell_labels(face_count: int, adjacency: np.ndarray) -> np.ndarray:
    """Label each face with its shell: union-find over shared edges."""
    parent = list(range(face_count))

    def find(item: int) -> int:
        root = item
        while parent[root] != root:
            root = parent[root]
        while parent[item] != root:
            parent[item], item = root, parent[item]
        return root

    for first, second in adjacency.tolist():
        a, b = find(first), find(second)
        if a != b:
            parent[a] = b
    roots = np.fromiter((find(i) for i in range(face_count)), dtype=np.int64, count=face_count)
    return np.unique(roots, return_inverse=True)[1]


def analyse(mesh) -> MeshReport:
    """Count bodies and sealed voids and measure the mesh."""
    triangles = np.asarray(mesh.triangles, dtype=np.float64)
    # Faces are joined across an edge only when exactly two faces share it,
    # so two solids that merely touch along an edge stay separate shells.
    labels = _shell_labels(len(mesh.faces), np.asarray(mesh.face_adjacency))
    signed = (
        np.einsum("ij,ij->i", triangles[:, 0], np.cross(triangles[:, 1], triangles[:, 2])) / 6.0
    )
    shells = []
    for label in range(int(labels.max()) + 1):
        mask = labels == label
        points = triangles[mask].reshape(-1, 3)
        shells.append(
            Shell(
                signed_volume_mm3=float(signed[mask].sum()),
                faces=int(mask.sum()),
                bbox_min=tuple(float(v) for v in points.min(axis=0)),
                bbox_max=tuple(float(v) for v in points.max(axis=0)),
            )
        )
    # Largest first: a stable order whatever the renderer emitted.
    shells.sort(key=lambda s: -abs(s.signed_volume_mm3))
    bounds = np.asarray(mesh.bounds, dtype=np.float64)
    return MeshReport(
        faces=int(len(mesh.faces)),
        vertices=int(len(mesh.vertices)),
        watertight=bool(mesh.is_watertight),
        winding_consistent=bool(mesh.is_winding_consistent),
        shells=tuple(shells),
        volume_mm3=float(signed.sum()),
        bbox_min=tuple(float(v) for v in bounds[0]),
        bbox_max=tuple(float(v) for v in bounds[1]),
    )


def segment_hits(triangles: np.ndarray, start, end) -> np.ndarray:
    """Where the segment ``start``-``end`` meets the surface.

    Returns the sorted positions along the segment (0 at ``start``, 1 at
    ``end``), one per crossed surface point. Faces that the segment only
    lies in (coplanar) are not reported.
    """
    a = np.asarray(start, dtype=np.float64)
    d = np.asarray(end, dtype=np.float64) - a
    v0, v1, v2 = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    scale = np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1) * np.linalg.norm(d)
    usable = np.abs(det) > 1e-12 * np.maximum(scale, 1e-300)
    inv = np.zeros_like(det)
    inv[usable] = 1.0 / det[usable]
    s = a - v0
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = np.einsum("j,ij->i", d, q) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    tol = 1e-9
    hit = usable & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol) & (t >= -tol) & (t <= 1 + tol)
    positions = np.sort(t[hit])
    if positions.size < 2:
        return positions
    # A crossing exactly on an edge is seen by both neighbouring faces.
    keep = np.concatenate(([True], np.diff(positions) > 1e-7))
    return positions[keep]


# Three directions with no simple relation to the axes of a drawn part.
_PROBE_DIRECTIONS = np.array(
    [
        [0.5463024898437905, 0.7071067811865476, 0.4489701484346237],
        [-0.3826834323650898, 0.2798481423331830, 0.8804762392171493],
        [0.2705980500730985, -0.8535533905932737, 0.4453504188611185],
    ]
)


def point_inside(mesh, point) -> bool:
    """True when ``point`` lies in material (majority of three ray counts)."""
    triangles = np.asarray(mesh.triangles, dtype=np.float64)
    origin = np.asarray(point, dtype=np.float64)
    bounds = np.asarray(mesh.bounds, dtype=np.float64)
    reach = float(np.linalg.norm(bounds[1] - bounds[0]) + np.linalg.norm(origin - bounds[0]) + 1.0)
    votes = 0
    for direction in _PROBE_DIRECTIONS:
        unit = direction / np.linalg.norm(direction)
        hits = segment_hits(triangles, origin, origin + unit * reach)
        crossings = int(np.count_nonzero(hits > 1e-9))
        votes += crossings % 2
    return votes >= 2


def path_obstructions(mesh, start, end, radius_mm: float = 0.0) -> list[str]:
    """Reasons why the straight path ``start``-``end`` is not free of material.

    With ``radius_mm`` the same test is made on eight parallel lines on a
    circle of that radius around the path, so a bar or a beam of that size
    is checked rather than a line. An empty list means the path is clear.
    """
    triangles = np.asarray(mesh.triangles, dtype=np.float64)
    a = np.asarray(start, dtype=np.float64)
    b = np.asarray(end, dtype=np.float64)
    axis = b - a
    length = float(np.linalg.norm(axis))
    if length == 0.0:
        raise ValueError("a path needs two different end points")
    offsets = [np.zeros(3)]
    if radius_mm > 0.0:
        unit = axis / length
        helper = np.array([1.0, 0.0, 0.0]) if abs(unit[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        side1 = np.cross(unit, helper)
        side1 /= np.linalg.norm(side1)
        side2 = np.cross(unit, side1)
        for k in range(8):
            angle = 2.0 * np.pi * k / 8.0
            offsets.append(radius_mm * (np.cos(angle) * side1 + np.sin(angle) * side2))
    # Lines that fail in the same way are reported together.
    found: dict[str, list[int]] = {}
    for index, offset in enumerate(offsets):
        p0, p1 = a + offset, b + offset
        if point_inside(mesh, p0):
            found.setdefault("the start point lies inside material", []).append(index)
            continue
        hits = segment_hits(triangles, p0, p1)
        if hits.size:
            first = float(hits[0]) * length
            found.setdefault(f"blocked by material {first:.2f} mm from the start", []).append(index)
    problems = []
    for problem, lines in found.items():
        parts = []
        if 0 in lines:
            parts.append("centre line")
        around = sum(1 for index in lines if index > 0)
        if around:
            parts.append(f"{around} of 8 lines at radius {radius_mm:g} mm")
        problems.append(f"{' and '.join(parts)}: {problem}")
    return problems


def material_along(mesh, start, end) -> float:
    """Millimetres of material that the straight line ``start``-``end`` passes through.

    Put both end points clear of any surface: a point exactly on a face has
    no defined side.
    """
    triangles = np.asarray(mesh.triangles, dtype=np.float64)
    a = np.asarray(start, dtype=np.float64)
    b = np.asarray(end, dtype=np.float64)
    length = float(np.linalg.norm(b - a))
    inside = point_inside(mesh, a)
    total, previous = 0.0, 0.0
    for position in segment_hits(triangles, a, b).tolist():
        if inside:
            total += position - previous
        inside = not inside
        previous = position
    if inside:
        total += 1.0 - previous
    return total * length


def load_and_analyse(path: Path):
    mesh = load(path)
    return mesh, analyse(mesh)
