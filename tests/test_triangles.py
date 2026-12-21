"""Triangle invariants, filters and similarity fitting (docs/IDE_PROMPT.md §9)."""

import numpy as np
import pytest

from core.matching import apply_transform, fit_similarity_cv, fit_similarity_lsq
from core.triangles import build_triangles, vertex_correspondences

import cv2


def _similarity(rng):
    th = rng.uniform(0, 2 * np.pi)
    s = rng.uniform(0.1, 50)
    t = rng.uniform(-500, 500, 2)
    R = s * np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    return np.hstack([R, t[:, None]])


def _random_triangle(rng):
    while True:
        p = rng.uniform(-10, 10, (3, 2))
        ts = build_triangles(p, min_angle_deg=15, ambiguity_tol=0.05)
        if len(ts):
            return p


def test_invariants_unchanged_by_similarity():
    rng = np.random.default_rng(0)
    for _ in range(200):
        p = _random_triangle(rng)
        q = apply_transform(_similarity(rng), p)
        a, b = build_triangles(p, 0, 0), build_triangles(q, 0, 0)
        assert np.allclose(a.inv, b.inv, atol=1e-9)
        assert a.orient[0] == b.orient[0]
        assert np.array_equal(a.verts, b.verts)  # same canonical vertex order


def test_reflection_keeps_invariant_flips_orientation():
    rng = np.random.default_rng(1)
    for _ in range(200):
        p = _random_triangle(rng)
        q = p * np.array([-1.0, 1.0])  # mirror
        a, b = build_triangles(p, 0, 0), build_triangles(q, 0, 0)
        assert np.allclose(a.inv, b.inv, atol=1e-9)
        assert a.orient[0] == -b.orient[0]
        # no orientation-consistent correspondence exists for a mirrored, unambiguous triangle
        assert vertex_correspondences(a, 0, b, 0) == []


def test_collinear_and_thin_triangles_rejected():
    # 1:1:2 collinear triple passes a side-ratio test but has a 0 deg angle
    collinear = np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]])
    assert len(build_triangles(collinear, min_angle_deg=10, ambiguity_tol=0.02)) == 0
    # 5 deg smallest angle: kept at 1 deg limit, rejected at 10 deg
    thin = np.array([[0.0, 0.0], [10.0, 0.0], [10 * np.cos(np.radians(5)), 10 * np.sin(np.radians(5))]])
    assert len(build_triangles(thin, min_angle_deg=1, ambiguity_tol=0.02)) == 1
    assert len(build_triangles(thin, min_angle_deg=10, ambiguity_tol=0.02)) == 0


def test_ambiguous_ordering_yields_multiple_correspondences():
    # isosceles: L2 == L3, so v2/v3 cannot be told apart by side length
    iso = np.array([[0.0, 0.0], [4.0, 0.0], [2.0, 6.0]])
    a = build_triangles(iso, 10, 0.02)
    assert a.amb23[0] and not a.amb12[0]
    # matching it against itself rotated by 180 deg about its apex axis -> both orderings tried
    corr = vertex_correspondences(a, 0, a, 0)
    assert len(corr) >= 1
    # perturb so the canonical order of L2/L3 swaps in the second copy
    iso2 = iso + np.array([[0, 0], [0.05, 0], [0, 0]])
    b = build_triangles(iso2[[0, 1, 2]], 10, 0.02)
    corr_ab = vertex_correspondences(a, 0, b, 0)
    # at least one correspondence must map the apex (index 2) to the apex
    assert any(dict(zip(va, vb))[2] == 2 for va, vb in corr_ab)
    # an equilateral triangle is ambiguous in both positions: 3 rotations are consistent
    eq = np.array([[0.0, 0.0], [1.0, 0.0], [0.5, np.sqrt(3) / 2]])
    e = build_triangles(eq, 10, 0.02)
    assert len(vertex_correspondences(e, 0, e, 0)) == 3


def test_min_side_filter():
    p = np.array([[0.0, 0.0], [20.0, 0.0], [10.0, 25.0]])  # shortest side 20
    assert len(build_triangles(p, 10, 0.02, min_side=15)) == 1
    assert len(build_triangles(p, 10, 0.02, min_side=25)) == 0


def test_similarity_fits_recover_transform_and_never_reflect():
    rng = np.random.default_rng(2)
    for _ in range(50):
        A = _similarity(rng)
        src = rng.uniform(-10, 10, (6, 2))
        dst = apply_transform(A, src)
        assert np.allclose(fit_similarity_lsq(src, dst), A, atol=1e-6)
        assert np.allclose(fit_similarity_cv(src, dst, cv2.RANSAC), A, atol=1e-3 * np.abs(A).max())
    # mirrored target: the best similarity cannot reproduce it (no reflection)
    src = rng.uniform(-10, 10, (6, 2))
    A_m = fit_similarity_lsq(src, src * np.array([-1.0, 1.0]))
    assert np.linalg.det(A_m[:, :2]) >= 0
