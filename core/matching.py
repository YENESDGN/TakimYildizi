"""Triangle-invariant hypothesis generation, verification and recentering
(docs/IDE_PROMPT.md §5.3 and §13).

Pipeline inside ``recognize``:
 1. Image triangles (with the min_side_px filter) are queried against one
    KD-tree holding the invariants of every enabled constellation.
 2. Each invariant match with an orientation-consistent vertex correspondence
    is a hypothesis and one vote for its constellation. Per constellation the
    best ``max_hypotheses`` (by invariant distance) are kept.
 3. Coarse pre-verification (all hypotheses, vectorised): least-squares
    similarity from the 3 vertex pairs, template projected, distinct image
    stars within ``r_frac_coarse`` counted.
 4. The best ``recenter_top_k`` per constellation are recentered
    (``recenter_iters`` times): image centre -> template plane -> sky ->
    template re-projected about that point -> similarity re-fitted.
 5. Final verification with the narrow radius r = max(r_min_px, r_frac * diameter),
    one refit with all matches, re-count, score; best hypothesis per constellation.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from itertools import chain

import cv2
import numpy as np
from scipy.spatial import KDTree

from core import scoring
from core.catalog import Catalog, Constellation, gnomonic_unproject
from core.config import MatchParams, ScoreParams
from core.models import MatchResult, Star
from core.triangles import (
    PERMUTATION_PARITY,
    PERMUTATIONS,
    TriangleSet,
    allowed_permutations,
    build_triangles,
)


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def image_center(image_size: tuple[int, int]) -> np.ndarray:
    """Optical-axis pixel for an image of size (width, height) (pixel-centre convention)."""
    w, h = image_size
    return np.array([(w - 1) / 2.0, (h - 1) / 2.0])


def apply_transform(A: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Apply a 2x3 transform to (N, 2) points."""
    return np.asarray(pts, float) @ A[:, :2].T + A[:, 2]


def similarity_scale(A: np.ndarray) -> float:
    return float(np.hypot(A[0, 0], A[1, 0]))


def invert_similarity(A: np.ndarray) -> np.ndarray:
    m_inv = np.linalg.inv(A[:, :2])
    return np.hstack([m_inv, -m_inv @ A[:, 2:3]])


def fit_similarity_lsq(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Closed-form least-squares similarity (rotation + uniform scale + translation,
    never a reflection) mapping src -> dst. Vectorised: (..., K, 2) -> (..., 2, 3)."""
    z = src[..., 0] + 1j * src[..., 1]
    w = dst[..., 0] + 1j * dst[..., 1]
    zm, wm = z.mean(axis=-1, keepdims=True), w.mean(axis=-1, keepdims=True)
    zc, wc = z - zm, w - wm
    a = (np.conj(zc) * wc).sum(axis=-1) / np.maximum((np.abs(zc) ** 2).sum(axis=-1), 1e-300)
    b = wm[..., 0] - a * zm[..., 0]
    row0 = np.stack([a.real, -a.imag, b.real], axis=-1)
    row1 = np.stack([a.imag, a.real, b.imag], axis=-1)
    return np.stack([row0, row1], axis=-2)


def fit_similarity_cv(src: np.ndarray, dst: np.ndarray, method: int, threshold: float = 3.0) -> np.ndarray | None:
    """cv2.estimateAffinePartial2D wrapper (similarity, no reflection). None on failure."""
    if len(src) < 2:
        return None
    A, _ = cv2.estimateAffinePartial2D(np.asarray(src, np.float64), np.asarray(dst, np.float64),
                                       method=method, ransacReprojThreshold=float(threshold))
    if A is None or not np.all(np.isfinite(A)) or similarity_scale(A) <= 0:
        return None
    return A.astype(float)


def diameter(pts: np.ndarray) -> float:
    pts = np.asarray(pts, float)
    if len(pts) < 2:
        return 0.0
    d = pts[:, None, :] - pts[None, :, :]
    return float(np.sqrt((d ** 2).sum(-1)).max())


def greedy_match(projected: np.ndarray, stars_xy: np.ndarray, radius: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One-to-one matching, greedy by distance, within ``radius``.
    Returns (template_rows, star_idx, dist) sorted by template row."""
    if len(projected) == 0 or len(stars_xy) == 0:
        e = np.zeros(0, int)
        return e, e, np.zeros(0)
    d = np.linalg.norm(projected[:, None, :] - stars_xy[None, :, :], axis=-1)
    ti, si = np.nonzero(d <= radius)
    order = np.argsort(d[ti, si], kind="stable")
    used_t, used_s = set(), set()
    out_t, out_s, out_d = [], [], []
    for k in order:
        t, s = ti[k], si[k]
        if t in used_t or s in used_s:
            continue
        used_t.add(t); used_s.add(s)
        out_t.append(t); out_s.append(s); out_d.append(d[t, s])
    o = np.argsort(out_t)
    return np.array(out_t, int)[o], np.array(out_s, int)[o], np.array(out_d, float)[o]


# ---------------------------------------------------------------------------
# Catalog triangle index (cached on the Catalog object)
# ---------------------------------------------------------------------------

@dataclass
class _CatalogIndex:
    constellations: list[Constellation]
    tris: TriangleSet
    """verts index into each constellation's ``stars`` list."""
    owner: np.ndarray
    """(T,) index into ``constellations``."""
    tree: KDTree | None
    diam_deg: np.ndarray
    """Diameter of each template's use_for_matching stars, centre projection (deg)."""


def catalog_index(catalog: Catalog, params: MatchParams) -> _CatalogIndex:
    key = ("triangles", params.enabled_constellations, params.min_angle_deg, params.ambiguity_tol)
    if key in catalog.cache:
        return catalog.cache[key]
    cons = catalog.select(params.enabled_constellations)
    sets, owners, diams = [], [], []
    for k, con in enumerate(cons):
        pts = con.xy[con.match_idx]
        ts = build_triangles(pts, params.min_angle_deg, params.ambiguity_tol)
        ts.verts = con.match_idx[ts.verts]
        sets.append(ts)
        owners.append(np.full(len(ts), k, int))
        diams.append(diameter(pts))
    tris = TriangleSet.concat(sets)
    owner = np.concatenate(owners) if owners else np.zeros(0, int)
    idx = _CatalogIndex(cons, tris, owner, KDTree(tris.inv) if len(tris) else None, np.array(diams))
    catalog.cache[key] = idx
    return idx


# ---------------------------------------------------------------------------
# Hypotheses
# ---------------------------------------------------------------------------

@dataclass
class _Hypotheses:
    img_verts: np.ndarray   # (H, 3) indices into the star list
    cat_verts: np.ndarray   # (H, 3) indices into constellation.stars
    dist: np.ndarray        # (H,) invariant distance


def generate_hypotheses(idx: _CatalogIndex, img: TriangleSet, params: MatchParams) -> tuple[dict[int, _Hypotheses], np.ndarray]:
    """Return ({constellation k: hypotheses}, votes per constellation)."""
    n_con = len(idx.constellations)
    votes = np.zeros(n_con, int)
    if idx.tree is None or len(img) == 0:
        return {}, votes
    lists = idx.tree.query_ball_point(img.inv, r=params.invariant_tol)
    lens = np.fromiter((len(l) for l in lists), int, count=len(lists))
    if lens.sum() == 0:
        return {}, votes
    ii = np.repeat(np.arange(len(img)), lens)
    ci = np.fromiter(chain.from_iterable(lists), int, count=int(lens.sum()))
    dist = np.linalg.norm(idx.tris.inv[ci] - img.inv[ii], axis=1)

    allowed = allowed_permutations(idx.tris.amb12[ci] | img.amb12[ii], idx.tris.amb23[ci] | img.amb23[ii])
    o_img, o_cat = img.orient[ii], idx.tris.orient[ci]
    rows_p, rows_i, rows_c = [], [], []
    any_valid = np.zeros(len(ii), bool)
    for p, perm in enumerate(PERMUTATIONS):
        valid = allowed[p] & (o_img == o_cat * PERMUTATION_PARITY[p])
        if not valid.any():
            continue
        any_valid |= valid
        sel = np.flatnonzero(valid)
        rows_p.append(sel)
        rows_i.append(img.verts[ii[sel]])
        rows_c.append(idx.tris.verts[ci[sel]][:, perm])
    votes = np.bincount(idx.owner[ci[any_valid]], minlength=n_con)
    if not rows_p:
        return {}, votes

    sel = np.concatenate(rows_p)
    img_v, cat_v = np.concatenate(rows_i), np.concatenate(rows_c)
    owner, d = idx.owner[ci[sel]], dist[sel]

    out: dict[int, _Hypotheses] = {}
    for k in np.unique(owner):
        m = np.flatnonzero(owner == k)
        m = m[np.argsort(d[m], kind="stable")]
        # de-duplicate identical vertex correspondences, keep the closest
        _, first = np.unique(np.hstack([img_v[m], cat_v[m]]), axis=0, return_index=True)
        m = m[np.sort(first)][: params.max_hypotheses]
        out[int(k)] = _Hypotheses(img_v[m], cat_v[m], d[m])
    return out, votes


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

@dataclass
class _Candidate:
    k: int
    A: np.ndarray
    tangent: tuple[float, float]
    t_idx: np.ndarray       # indices into constellation.stars
    s_idx: np.ndarray       # indices into the star list
    resid: np.ndarray
    radius: float
    n_template: int         # template stars used for matching (M)
    score: float = 0.0
    breakdown: dict = field(default_factory=dict)


def coarse_rank(con: Constellation, diam_deg: float, hyp: _Hypotheses, xy: np.ndarray,
                params: MatchParams) -> tuple[np.ndarray, np.ndarray]:
    """Vectorised pre-verification. Returns (transforms (H, 2, 3), order best-first)."""
    A = fit_similarity_lsq(con.xy[hyp.cat_verts], xy[hyp.img_verts])
    tpl = con.xy[con.match_idx]
    P = np.einsum("hij,mj->hmi", A[:, :, :2], tpl) + A[:, None, :, 2]
    scale = np.hypot(A[:, 0, 0], A[:, 1, 0])
    r = np.maximum(params.r_min_px, params.r_frac_coarse * scale * diam_deg)
    D = np.linalg.norm(P[:, :, None, :] - xy[None, None, :, :], axis=-1)   # (H, M, N)
    nn, nd = D.argmin(-1), D.min(-1)
    ok = nd <= r[:, None]
    hit = np.zeros((len(A), len(xy)), bool)
    h_idx = np.broadcast_to(np.arange(len(A))[:, None], ok.shape)
    hit[h_idx[ok], nn[ok]] = True
    n_distinct = hit.sum(1)
    mean_norm_d = np.where(ok, nd / r[:, None], 1.0).mean(1)
    order = np.lexsort((mean_norm_d, hyp.dist, -n_distinct))
    return A, order


def verify(con: Constellation, k: int, A0: np.ndarray, xy: np.ndarray,
           center: np.ndarray | None, params: MatchParams) -> _Candidate:
    """Recenter (if an image centre is known) and run the final narrow verification."""
    mi = con.match_idx
    tangent = (con.center_ra_deg, con.center_dec_deg)
    tpl = con.xy
    A = A0

    if center is not None:
        for _ in range(params.recenter_iters):
            r_c = max(params.r_min_px, params.r_frac_coarse * similarity_scale(A) * diameter(tpl[mi]))
            t, s, _ = greedy_match(apply_transform(A, tpl[mi]), xy, r_c)
            if len(t) < 2:
                break
            c_tpl = apply_transform(invert_similarity(A), center[None, :])[0]
            ra_c, dec_c = gnomonic_unproject(c_tpl[0], c_tpl[1], *tangent)
            new_tangent = (float(ra_c), float(dec_c))
            new_tpl = con.project(*new_tangent)
            if not np.all(np.isfinite(new_tpl)):
                break
            A_new = fit_similarity_cv(new_tpl[mi][t], xy[s], cv2.LMEDS)
            if A_new is None:
                break
            tangent, tpl, A = new_tangent, new_tpl, A_new

    def _radius(A_):
        return max(params.r_min_px, params.r_frac * similarity_scale(A_) * diameter(tpl[mi]))

    r = _radius(A)
    t, s, d = greedy_match(apply_transform(A, tpl[mi]), xy, r)
    if len(t) >= 2:  # §5.3 step 5: refit once with all matches, re-count
        A_ref = fit_similarity_cv(tpl[mi][t], xy[s], cv2.RANSAC, threshold=r)
        if A_ref is not None:
            A = A_ref
            r = _radius(A)
            t, s, d = greedy_match(apply_transform(A, tpl[mi]), xy, r)
    return _Candidate(k, A, tangent, mi[t], s, d, r, len(mi))


def _rank_key(c: _Candidate, params: MatchParams) -> tuple:
    """Sort key, best = largest: acceptable, enough inliers, S, number of inliers (§13.11)."""
    sp, n = params.score, len(c.t_idx)
    if not sp.rank_eligible_first:
        return (c.score, n)
    return (not scoring.is_unknown(n, c.score, sp, c.n_template), n >= sp.min_inliers, c.score, n)


def _runner_up_score(best: list[_Candidate], sp: ScoreParams) -> float | None:
    """S2 of the confidence margin. Only rivals with enough inliers count, and each one is measured
    against its own acceptance threshold, so S1 - S2 compares like with like (§13.11)."""
    top, others = best[0], best[1:]
    if not sp.rank_eligible_first:
        return others[0].score if others else None
    t1 = scoring.score_threshold(top.n_template, sp)
    return max((c.score - scoring.score_threshold(c.n_template, sp) + t1
                for c in others if len(c.t_idx) >= sp.min_inliers), default=None)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def recognize(stars: list[Star], catalog: Catalog, params: MatchParams, *,
              image_size: tuple[int, int] | None = None, scale: float = 1.0) -> MatchResult:
    """Identify which catalog constellation the detected stars form.

    stars: detected stars, original px (any order).
    image_size: (width, height) in original px. Needed for recentering (§13.1):
        the image centre is taken as the optical axis. If None, recentering is skipped.
    scale: working/original resolution factor (DetectionResult.scale). The
        min_side_px filter is applied as min_side_px / scale in original px.
    """
    t_start = time.perf_counter()
    timing: dict[str, float] = {}
    xy = np.array([[s.x, s.y] for s in stars], float).reshape(-1, 2)
    flux = np.array([s.flux for s in stars], float)
    center = image_center(image_size) if image_size is not None else None

    t0 = time.perf_counter()
    idx = catalog_index(catalog, params)
    img = build_triangles(xy, params.min_angle_deg, params.ambiguity_tol,
                          min_side=params.min_side_px / scale if scale > 0 else params.min_side_px)
    timing["triangles"] = (time.perf_counter() - t0) * 1e3

    t0 = time.perf_counter()
    hyps, votes = generate_hypotheses(idx, img, params)
    timing["hypotheses"] = (time.perf_counter() - t0) * 1e3

    t0 = time.perf_counter()
    max_votes = int(votes.max()) if len(votes) else 0
    best: list[_Candidate] = []
    for k, hyp in hyps.items():
        con = idx.constellations[k]
        A_all, order = coarse_rank(con, idx.diam_deg[k], hyp, xy, params)
        cands = []
        for h in order[: max(1, params.recenter_top_k)]:
            c = verify(con, k, A_all[h], xy, center, params)
            matched = np.isin(con.match_idx, c.t_idx)
            # residuals / flux in the order of con.match_idx[matched]
            pos = {t: j for j, t in enumerate(c.t_idx)}
            order_m = [pos[t] for t in con.match_idx[matched]]
            c.score, c.breakdown = scoring.score_candidate(
                con.mags[con.match_idx], matched, c.resid[order_m], c.radius,
                flux[c.s_idx[order_m]], int(votes[k]), max_votes, params.score)
            cands.append(c)
        best.append(max(cands, key=lambda c: _rank_key(c, params)))
    best.sort(key=lambda c: _rank_key(c, params), reverse=True)
    timing["verify"] = (time.perf_counter() - t0) * 1e3

    sp = params.score
    candidates = [{"abbr": idx.constellations[c.k].abbr, "score": c.score, "n_inliers": len(c.t_idx),
                   "min_score": scoring.score_threshold(c.n_template, sp)} for c in best[: sp.n_candidates]]
    if not best:
        timing["total"] = (time.perf_counter() - t_start) * 1e3
        return MatchResult(status="unknown", abbr=None, confidence=0.0, score=0.0,
                           breakdown={"weighted_inliers": 0.0, "residual": 0.0, "brightness_corr": 0.0, "votes": 0.0},
                           transform=None, matches=[], candidates=[], n_detected=len(stars), n_inliers=0,
                           timing_ms=timing)

    top = best[0]
    s2 = _runner_up_score(best, sp)
    conf = scoring.confidence(top.score, s2, sp)
    n_inl = len(top.t_idx)
    unknown = scoring.is_unknown(n_inl, top.score, sp, top.n_template)
    timing["total"] = (time.perf_counter() - t_start) * 1e3
    return MatchResult(
        status="unknown" if unknown else "ok",
        abbr=None if unknown else idx.constellations[top.k].abbr,
        confidence=conf,
        score=top.score,
        breakdown=top.breakdown,
        transform=None if unknown else top.A.tolist(),
        matches=[] if unknown else [
            {"template_idx": int(t), "star_idx": int(s), "residual_px": float(d)}
            for t, s, d in zip(top.t_idx, top.s_idx, top.resid)],
        candidates=candidates,
        n_detected=len(stars),
        n_inliers=n_inl,
        timing_ms=timing,
        tangent_ra_deg=None if unknown else top.tangent[0],
        tangent_dec_deg=None if unknown else top.tangent[1],
    )
