"""Parameter dataclasses: defaults, dict round trip, immutability."""

import dataclasses
import json

import pytest

from core.config import (
    CatalogParams,
    DetectionParams,
    MatchParams,
    PipelineParams,
    RenderParams,
    ScoreParams,
)
from core.models import MatchResult

ALL = [CatalogParams, DetectionParams, ScoreParams, MatchParams, RenderParams, PipelineParams]


@pytest.mark.parametrize("cls", ALL)
def test_json_round_trip(cls):
    p = cls()
    d = json.loads(json.dumps(p.to_dict()))
    assert cls.from_dict(d) == p


def test_nested_round_trip_with_overrides():
    p = PipelineParams(
        detection=DetectionParams(k_mad=3.5, threshold_method="otsu"),
        match=MatchParams(enabled_constellations=("Ori", "Cas"), score=ScoreParams(min_score=0.6)),
    )
    q = PipelineParams.from_dict(json.loads(json.dumps(p.to_dict())))
    assert q == p
    assert q.match.enabled_constellations == ("Ori", "Cas")
    assert isinstance(q.match.score, ScoreParams)


def test_partial_dict_keeps_defaults_and_rejects_unknown():
    assert MatchParams.from_dict({"r_frac": 0.05}) == MatchParams(r_frac=0.05)
    with pytest.raises(ValueError):
        MatchParams.from_dict({"r_fraction": 0.05})


def test_frozen_and_hashable():
    p = MatchParams()
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.r_frac = 0.1  # type: ignore[misc]
    assert hash(p) == hash(MatchParams())
    assert dataclasses.replace(p, r_frac=0.1).r_frac == 0.1


def test_spec_defaults():
    d, m, s = DetectionParams(), MatchParams(), ScoreParams()
    assert (d.max_side, d.bg_ksize, d.denoise_sigma, d.k_mad, d.top_n) == (1600, 51, 1.0, 5.0, 40)  # §13.10
    assert (d.hot_pixel_median_ksize, d.min_noise_sigma) == (3, 0.3)  # §13.9
    assert (d.min_area, d.max_area_frac, d.max_elongation, d.saturation_level) == (2, 0.002, 3.0, 250.0)
    assert (m.invariant_tol, m.min_angle_deg, m.ambiguity_tol, m.max_hypotheses) == (0.02, 10.0, 0.02, 300)
    assert (m.r_min_px, m.r_frac) == (3.0, 0.04)
    assert (m.r_frac_coarse, m.recenter_top_k, m.recenter_iters, m.min_side_px) == (0.08, 20, 2, 30.0)  # §13
    assert (s.w_inliers, s.w_residual, s.w_brightness, s.w_votes) == (0.4, 0.5, 0.1, 0.0)  # §13.6
    assert (s.margin_scale, s.min_inliers, s.min_score) == (0.2, 5, 0.77)  # §13.8
    assert (s.rank_eligible_first, s.small_template, s.min_score_small) == (True, 5, 0.88)  # §13.11
    assert CatalogParams().match_mag_limit == 4.0


def test_match_result_has_contract_fields():
    names = {f.name for f in dataclasses.fields(MatchResult)}
    assert {"status", "abbr", "confidence", "score", "breakdown", "transform", "matches",
            "candidates", "n_detected", "n_inliers", "timing_ms",
            "tangent_ra_deg", "tangent_dec_deg"} <= names
