"""Point-set level matcher tests (docs/IDE_PROMPT.md §9, Phase 2).

Accuracy numbers are printed (run `pytest -s tests/test_matching.py`) and
recorded in docs/HANDOFF.md. Targets are NOT relaxed to make tests pass.
"""

from dataclasses import replace

import numpy as np
import pytest

from core.catalog import load_catalog
from core.config import MatchParams
from core.matching import _Candidate, _rank_key, _runner_up_score, recognize
from core.synthetic import make_point_set, make_random_point_set

N_PER_CLASS = 20
N_EMPTY = 100
SEED = 0


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


def _run(catalog, con, rng, params, **kw):
    stars, truth = make_point_set(con, rng, **kw)
    return recognize(stars, catalog, params, image_size=tuple(truth["image_size"])), truth


def test_top1_accuracy_point_sets(catalog):
    """Random similarity + off-axis position, stars below the photo's limiting magnitude
    missing (§13.8), 30% fake points. Target >= 90%."""
    params = MatchParams()
    rng = np.random.default_rng(SEED)
    per, top1, top3 = {}, 0, 0
    for con in catalog.select(params.enabled_constellations):
        hits = 0
        for _ in range(N_PER_CLASS):
            r, _ = _run(catalog, con, rng, params, drop_mode="maglimit", extra_frac=0.3)
            hits += r.abbr == con.abbr
            top3 += con.abbr in [c["abbr"] for c in r.candidates]
        per[con.abbr] = hits / N_PER_CLASS
        top1 += hits
    n = N_PER_CLASS * len(per)
    print(f"\npoint-set top-1 = {top1 / n:.3f}, top-3 (candidates) = {top3 / n:.3f}; per class: {per}")
    assert top1 / n >= 0.90, f"top-1 {top1 / n:.3f} below 0.90 target (see docs/HANDOFF.md §7)"


def test_ideal_conditions_near_perfect(catalog):
    """No noise, nothing missing, no fakes: the matcher itself must not be the bottleneck."""
    params = MatchParams()
    rng = np.random.default_rng(SEED)
    hits = n = 0
    for con in catalog:
        for _ in range(5):
            r, _ = _run(catalog, con, rng, params, noise_px=0.0, drop_frac=0.0, extra_frac=0.0)
            hits += r.abbr == con.abbr
            n += 1
    print(f"\nideal-condition top-1 = {hits / n:.3f}")
    assert hits / n >= 0.95


def test_empty_field_mostly_unknown(catalog):
    params = MatchParams()
    rng = np.random.default_rng(SEED)
    unknown = sum(
        recognize(s, catalog, params, image_size=tuple(t["image_size"])).status == "unknown"
        for s, t in (make_random_point_set(rng) for _ in range(N_EMPTY)))
    print(f"\nempty-field unknown rate = {unknown / N_EMPTY:.3f}")
    assert unknown / N_EMPTY > 0.5


def test_true_inliers_found_by_verification(catalog):
    """Restricted to the true constellation, verification recovers almost all real stars."""
    rng = np.random.default_rng(SEED)
    ratios = []
    for con in catalog:
        params = replace(MatchParams(), enabled_constellations=(con.abbr,))
        for _ in range(5):
            r, truth = _run(catalog, con, rng, params, drop_mode="maglimit")
            correct = sum(truth["star_template_idx"][m["star_idx"]] == m["template_idx"] for m in r.matches)
            ratios.append(correct / max(truth["n_real"], 1))
    print(f"\ncorrect inliers / real stars = {np.mean(ratios):.3f}")
    assert np.mean(ratios) >= 0.9


def test_recentering_reduces_off_axis_residual(catalog):
    """§13.1: with the constellation 25 deg off the optical axis, recentering shrinks residuals."""
    res = {}
    for iters in (0, 2):
        params = replace(MatchParams(), recenter_iters=iters)
        rng = np.random.default_rng(SEED)
        vals = []
        for con in catalog:
            params_k = replace(params, enabled_constellations=(con.abbr,))
            for _ in range(3):
                r, _ = _run(catalog, con, rng, params_k, offset_deg=25.0, scale_px=400.0,
                            noise_px=0.0, drop_frac=0.0, extra_frac=0.0)
                if r.matches:
                    vals.append(np.mean([m["residual_px"] for m in r.matches]))
        res[iters] = float(np.mean(vals))
    print(f"\nmean residual px at 25 deg off-axis: no recentering {res[0]:.2f}, 2 iterations {res[2]:.2f}")
    assert res[2] < 0.5 * res[0]


def test_result_contract_and_determinism(catalog):
    rng = np.random.default_rng(3)
    stars, truth = make_point_set(catalog["Ori"], rng)
    a = recognize(stars, catalog, MatchParams(), image_size=tuple(truth["image_size"]))
    b = recognize(stars, catalog, MatchParams(), image_size=tuple(truth["image_size"]))
    da, db = a.to_dict(), b.to_dict()
    da.pop("timing_ms"); db.pop("timing_ms")
    assert da == db
    assert a.status == "ok" and a.abbr == "Ori"
    assert set(a.breakdown) >= {"weighted_inliers", "residual", "brightness_corr", "votes"}
    assert len(a.transform) == 2 and len(a.transform[0]) == 3
    assert a.tangent_ra_deg is not None and a.n_detected == len(stars)
    assert all(set(m) == {"template_idx", "star_idx", "residual_px"} for m in a.matches)
    assert 1 <= len(a.candidates) <= 3 and a.candidates[0]["abbr"] == "Ori"


def test_min_side_px_uses_scale(catalog):
    """min_side_px is in working px: with scale=0.5 the effective limit in original px doubles."""
    rng = np.random.default_rng(4)
    stars, truth = make_point_set(catalog["UMa"], rng, scale_px=300.0, extra_frac=0.0)
    p = replace(MatchParams(), min_side_px=100.0)
    r1 = recognize(stars, catalog, p, image_size=tuple(truth["image_size"]), scale=1.0)
    r2 = recognize(stars, catalog, p, image_size=tuple(truth["image_size"]), scale=0.25)
    # scale 1: limit 100 px -> triangles remain; scale 0.25: limit 400 px > template diameter -> none
    assert r1.candidates
    assert r2.candidates == [] and r2.status == "unknown"


def test_empty_input(catalog):
    r = recognize([], catalog, MatchParams())
    assert r.status == "unknown" and r.abbr is None and r.n_detected == 0


def _candidate(k, n, score, n_template):
    z = np.zeros(n)
    return _Candidate(k, np.zeros((2, 3)), (0.0, 0.0), z, z, z, 1.0, n_template, score)


def test_unacceptable_candidate_does_not_outrank_an_acceptable_one():
    """§13.11: Cassiopeia matched on 3-4 of its 5 stars reaches S = 0.89 but can never be accepted."""
    params = MatchParams()
    right = _candidate(0, 9, 0.784, 12)
    too_few, small_weak, below = _candidate(1, 4, 0.869, 5), _candidate(2, 5, 0.818, 5), _candidate(3, 6, 0.74, 8)
    order = sorted([too_few, small_weak, below, right], key=lambda c: _rank_key(c, params), reverse=True)
    assert [c.k for c in order] == [0, 2, 3, 1]
    literal = replace(params, score=replace(params.score, rank_eligible_first=False))
    assert max([too_few, small_weak, below, right], key=lambda c: _rank_key(c, literal)) is too_few


def test_runner_up_is_measured_against_its_own_threshold():
    sp = MatchParams().score
    top, few, small, plain = _candidate(0, 8, 0.853, 9), _candidate(1, 4, 0.89, 5), _candidate(2, 5, 0.82, 5), _candidate(3, 6, 0.70, 9)
    gap = sp.min_score_small - sp.min_score
    assert _runner_up_score([top, few, small, plain], sp) == pytest.approx(0.82 - gap)   # not 0.89, not 0.82
    assert _runner_up_score([top, few], sp) is None
    assert _runner_up_score([top, few], replace(sp, rank_eligible_first=False)) == 0.89


def test_confidence_ignores_rivals_without_enough_matches(catalog):
    """A near-perfect sky must not get a low confidence because of a 3-4 star fit to another template."""
    params = MatchParams()
    literal = replace(params, score=replace(params.score, rank_eligible_first=False))
    rng = np.random.default_rng(SEED)
    new, old = [], []
    for con in catalog:
        for _ in range(5):
            stars, truth = make_point_set(con, rng, drop_frac=0.0, extra_frac=1.0)
            size = tuple(truth["image_size"])
            r = recognize(stars, catalog, params, image_size=size)
            if r.abbr == con.abbr:
                new.append(r.confidence)
                old.append(recognize(stars, catalog, literal, image_size=size).confidence)
    print(f"\nmedian confidence of correct results: {np.median(new):.2f} (rank by S alone: {np.median(old):.2f})")
    assert np.median(new) > 0.8 and np.mean(new) > np.mean(old)
