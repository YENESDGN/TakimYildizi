"""Triangle generation, scale/rotation-invariant descriptors and filters (docs/IDE_PROMPT.md §5.2).

For a triangle with sides L1 <= L2 <= L3 the invariant is f = (L1/L3, L2/L3).
Canonical vertex order: vertex k is the one OPPOSITE side L_{k+1}
(v1 opposite the shortest side, v3 opposite the longest). The orientation is
the sign of (v2 - v1) x (v3 - v1) in that order; a similarity transform keeps
it, a reflection flips it.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np

# Vertex permutations considered when side ordering is ambiguous.
# perm[k] = which canonical vertex of the OTHER triangle corresponds to vertex k.
PERMUTATIONS = np.array([
    [0, 1, 2],  # identity
    [1, 0, 2],  # swap v1<->v2  (needs L1 ~ L2)
    [0, 2, 1],  # swap v2<->v3  (needs L2 ~ L3)
    [1, 2, 0],  # 3-cycles and the remaining swap: need both (near-equilateral)
    [2, 0, 1],
    [2, 1, 0],
])
PERMUTATION_PARITY = np.array([1, -1, -1, 1, 1, -1])
"""+1 for even permutations (orientation kept), -1 for odd (orientation flipped)."""


@dataclass
class TriangleSet:
    verts: np.ndarray
    """(T, 3) int point indices in canonical order."""
    inv: np.ndarray
    """(T, 2) invariants (L1/L3, L2/L3)."""
    orient: np.ndarray
    """(T,) int8, sign of the cross product in canonical order (+1 / -1)."""
    amb12: np.ndarray
    """(T,) bool, (L2 - L1) / L3 < ambiguity_tol: v1/v2 order unreliable."""
    amb23: np.ndarray
    """(T,) bool, (L3 - L2) / L3 < ambiguity_tol: v2/v3 order unreliable."""
    sides: np.ndarray
    """(T, 3) sorted side lengths L1 <= L2 <= L3 (input units)."""

    def __len__(self) -> int:
        return len(self.verts)

    @staticmethod
    def empty() -> TriangleSet:
        return TriangleSet(np.zeros((0, 3), int), np.zeros((0, 2)), np.zeros(0, np.int8),
                           np.zeros(0, bool), np.zeros(0, bool), np.zeros((0, 3)))

    def subset(self, mask: np.ndarray) -> TriangleSet:
        return TriangleSet(self.verts[mask], self.inv[mask], self.orient[mask],
                           self.amb12[mask], self.amb23[mask], self.sides[mask])

    @staticmethod
    def concat(sets: list[TriangleSet]) -> TriangleSet:
        if not sets:
            return TriangleSet.empty()
        return TriangleSet(*(np.concatenate([getattr(s, f) for s in sets])
                             for f in ("verts", "inv", "orient", "amb12", "amb23", "sides")))


def smallest_angle_deg(sides: np.ndarray) -> np.ndarray:
    """Smallest interior angle (opposite L1) from sorted sides (T, 3), law of cosines."""
    l1, l2, l3 = sides[:, 0], sides[:, 1], sides[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        cos_a = (l2**2 + l3**2 - l1**2) / (2.0 * l2 * l3)
    return np.degrees(np.arccos(np.clip(np.nan_to_num(cos_a, nan=1.0), -1.0, 1.0)))


def build_triangles(points: np.ndarray, min_angle_deg: float, ambiguity_tol: float,
                    min_side: float = 0.0) -> TriangleSet:
    """All triangles over ``points`` (N, 2) that pass the filters.

    Discards triangles whose smallest interior angle is below ``min_angle_deg``
    (near-collinear; a side-ratio test alone misses e.g. 1:1:2 collinear triples)
    or whose shortest side is below ``min_side`` (same units as ``points``).
    Ambiguous side orderings are flagged, not discarded.
    """
    pts = np.asarray(points, dtype=float).reshape(-1, 2)
    if len(pts) < 3:
        return TriangleSet.empty()
    tri = np.array(list(combinations(range(len(pts)), 3)), dtype=int)
    a, b, c = pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]]
    # side opposite each vertex column
    opp = np.column_stack([np.linalg.norm(b - c, axis=1),
                           np.linalg.norm(a - c, axis=1),
                           np.linalg.norm(a - b, axis=1)])
    order = np.argsort(opp, axis=1, kind="stable")
    sides = np.take_along_axis(opp, order, axis=1)
    verts = np.take_along_axis(tri, order, axis=1)

    keep = (sides[:, 2] > 0) & (smallest_angle_deg(sides) >= min_angle_deg) & (sides[:, 0] >= min_side)
    sides, verts = sides[keep], verts[keep]

    inv = sides[:, :2] / sides[:, 2:3]
    v1, v2, v3 = pts[verts[:, 0]], pts[verts[:, 1]], pts[verts[:, 2]]
    e1, e2 = v2 - v1, v3 - v1
    orient = np.sign(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).astype(np.int8)
    amb12 = (sides[:, 1] - sides[:, 0]) / sides[:, 2] < ambiguity_tol
    amb23 = (sides[:, 2] - sides[:, 1]) / sides[:, 2] < ambiguity_tol
    return TriangleSet(verts, inv, orient, amb12, amb23, sides)


def allowed_permutations(amb12: np.ndarray, amb23: np.ndarray) -> np.ndarray:
    """(P, len) bool: which entries of PERMUTATIONS are admissible given ambiguity flags."""
    amb12, amb23 = np.asarray(amb12, bool), np.asarray(amb23, bool)
    both = amb12 & amb23
    return np.stack([np.ones_like(amb12), amb12, amb23, both, both, both])


def vertex_correspondences(tri_a: TriangleSet, i: int, tri_b: TriangleSet, j: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """Orientation-consistent vertex correspondences between triangle ``i`` of ``tri_a``
    and triangle ``j`` of ``tri_b``: list of (verts_a, verts_b), aligned index arrays."""
    amb12 = tri_a.amb12[i] | tri_b.amb12[j]
    amb23 = tri_a.amb23[i] | tri_b.amb23[j]
    allowed = allowed_permutations(np.array([amb12]), np.array([amb23]))[:, 0]
    out = []
    for p, perm in enumerate(PERMUTATIONS):
        if allowed[p] and tri_a.orient[i] == tri_b.orient[j] * PERMUTATION_PARITY[p]:
            out.append((tri_a.verts[i], tri_b.verts[j][perm]))
    return out
