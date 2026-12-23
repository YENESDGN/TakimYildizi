"""Weighted score, confidence and the 'unknown' decision (docs/IDE_PROMPT.md §5.4).

    S = w1 * n / M                      (§13.6; spec §5.4 had sum_matched(p_i) / sum_all(p_i))
      + w2 * (1 - mean_residual / r)
      + w3 * max(0, rho)
      + w4 * votes / max_votes
    n, M = matched / use_for_matching template stars; p_i = 10 ** (-0.4 * m_i) is still
    reported as breakdown["brightness_weighted_inliers"]
    conf = S1 * min(1, (S1 - S2) / margin_scale)
"""

from __future__ import annotations

import numpy as np
from scipy.stats import rankdata

from core.config import ScoreParams


def brightness_weights(mags: np.ndarray) -> np.ndarray:
    return 10.0 ** (-0.4 * np.asarray(mags, dtype=float))


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman rank correlation; 0.0 when undefined (n < 2 or a constant input)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2:
        return 0.0
    ra, rb = rankdata(a), rankdata(b)
    sa, sb = ra.std(), rb.std()
    if sa == 0 or sb == 0:
        return 0.0
    return float(np.mean((ra - ra.mean()) * (rb - rb.mean())) / (sa * sb))


def score_candidate(template_mags: np.ndarray, matched: np.ndarray, residuals_px: np.ndarray,
                    radius_px: float, matched_flux: np.ndarray, votes: int, max_votes: int,
                    params: ScoreParams) -> tuple[float, dict[str, float]]:
    """Score one constellation hypothesis.

    template_mags: mags of the template's use_for_matching stars (M,).
    matched: bool (M,) — which of those stars got a match.
    residuals_px, matched_flux: per match, in the order of ``template_mags[matched]``.

    Returns (S, breakdown). The four contract keys hold the UNWEIGHTED terms of
    the formula, so S = w . (weighted_inliers, residual, brightness_corr, votes);
    raw values are added under residual_px, rho, votes_raw, radius_px.
    """
    p = brightness_weights(template_mags)
    bwi = float(p[matched].sum() / p.sum()) if p.sum() > 0 else 0.0
    n = int(matched.sum())
    wi = n / len(matched) if len(matched) else 0.0
    mean_res = float(np.mean(residuals_px)) if n else float("nan")
    res_term = max(0.0, 1.0 - mean_res / radius_px) if n and radius_px > 0 else 0.0
    rho = spearman(matched_flux, -np.asarray(template_mags)[matched]) if n >= params.min_matches_for_corr else 0.0
    v = votes / max_votes if max_votes > 0 else 0.0
    s = (params.w_inliers * wi + params.w_residual * res_term
         + params.w_brightness * max(0.0, rho) + params.w_votes * v)
    breakdown = {
        "weighted_inliers": wi,
        "residual": res_term,
        "brightness_corr": max(0.0, rho),
        "votes": v,
        "residual_px": mean_res,
        "rho": rho,
        "votes_raw": int(votes),
        "brightness_weighted_inliers": bwi,
        "radius_px": float(radius_px),
    }
    return float(s), breakdown


def confidence(s1: float, s2: float | None, params: ScoreParams) -> float:
    """conf = S1 * min(1, (S1 - S2) / m); S2 = 0 when there is no runner-up."""
    s2 = 0.0 if s2 is None else s2
    if params.margin_scale <= 0:
        return float(s1)
    return float(s1 * min(1.0, max(0.0, s1 - s2) / params.margin_scale))


def score_threshold(n_template: int | None, params: ScoreParams) -> float:
    """Minimum accepted score for a template with `n_template` match stars (§13.11)."""
    small = n_template is not None and n_template <= params.small_template
    return params.min_score_small if small else params.min_score


def is_unknown(n_inliers: int, s1: float, params: ScoreParams, n_template: int | None = None) -> bool:
    return n_inliers < params.min_inliers or s1 < score_threshold(n_template, params)
