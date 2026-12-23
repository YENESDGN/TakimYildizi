"""Score, confidence and 'unknown' rule (docs/IDE_PROMPT.md §5.4)."""

import numpy as np
import pytest

from core.config import ScoreParams
from core.scoring import confidence, is_unknown, score_candidate, score_threshold, spearman


def test_spearman():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 1, 1], [1, 2, 3]) == 0.0
    assert spearman([1], [2]) == 0.0


def test_score_formula():
    p = ScoreParams()
    mags = np.array([0.0, 1.0, 2.0, 3.0])
    matched = np.array([True, True, True, False])
    s, b = score_candidate(mags, matched, residuals_px=np.array([1.0, 2.0, 3.0]), radius_px=10.0,
                           matched_flux=np.array([100.0, 40.0, 16.0]), votes=5, max_votes=10, params=p)
    w = 10 ** (-0.4 * mags)
    assert b["weighted_inliers"] == pytest.approx(3 / 4)          # n / M (§13.6)
    assert b["brightness_weighted_inliers"] == pytest.approx(w[:3].sum() / w.sum())
    assert b["residual"] == pytest.approx(1 - 2.0 / 10.0)
    assert b["brightness_corr"] == pytest.approx(1.0)
    assert b["votes"] == pytest.approx(0.5)
    expected = p.w_inliers * 0.75 + p.w_residual * 0.8 + p.w_brightness * 1.0 + p.w_votes * 0.5
    assert s == pytest.approx(expected)


def test_brightness_corr_zero_below_three_matches():
    p = ScoreParams()
    mags = np.array([0.0, 1.0, 2.0])
    s, b = score_candidate(mags, np.array([True, True, False]), np.array([0.0, 0.0]), 5.0,
                           np.array([10.0, 5.0]), 1, 1, p)
    assert b["brightness_corr"] == 0.0


def test_confidence_and_unknown():
    p = ScoreParams()
    assert confidence(0.8, 0.5, p) == pytest.approx(0.8)           # margin >= m
    assert confidence(0.8, 0.7, p) == pytest.approx(0.8 * 0.5)     # margin 0.1 / 0.2
    assert confidence(0.8, None, p) == pytest.approx(0.8)
    ms, mi = p.min_score, p.min_inliers
    assert is_unknown(mi - 1, 0.99, p) and is_unknown(10, ms - 0.01, p) and not is_unknown(mi, ms, p)


def test_small_templates_need_a_higher_score():
    """§13.11: five stars are matched by chance too often for the normal threshold."""
    p = ScoreParams()
    assert score_threshold(5, p) == p.min_score_small > score_threshold(6, p) == p.min_score
    s = (p.min_score + p.min_score_small) / 2
    assert is_unknown(5, s, p, n_template=5) and not is_unknown(5, s, p, n_template=8)
