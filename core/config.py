"""All tunable parameters, as frozen dataclasses with their defaults.

Every function that has a tunable value takes one of these objects as an
argument; nothing tunable is hard-coded elsewhere. Objects are immutable
(use ``dataclasses.replace`` to derive variants for parameter sweeps), hashable
(usable as cache keys) and convertible to/from plain dicts for JSON logging.

Defaults follow docs/IDE_PROMPT.md §5 and the approved changes in §13.
"""

from __future__ import annotations

import dataclasses
import typing
from dataclasses import dataclass, field
from typing import Any, Literal, Self


class _ParamsMixin:
    """``to_dict`` / ``from_dict`` for (possibly nested) parameter dataclasses."""

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)  # type: ignore[arg-type]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from a dict (e.g. a ``*_params.json``). Missing keys keep defaults;
        unknown keys raise ``ValueError``; JSON lists become tuples."""
        hints = typing.get_type_hints(cls)
        known = {f.name for f in dataclasses.fields(cls)}  # type: ignore[arg-type]
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"{cls.__name__}: unknown parameter(s) {sorted(unknown)}")
        kwargs: dict[str, Any] = {}
        for name, value in data.items():
            hint = hints[name]
            if isinstance(hint, type) and issubclass(hint, _ParamsMixin) and isinstance(value, dict):
                value = hint.from_dict(value)
            elif isinstance(value, list):
                value = tuple(value)
            kwargs[name] = value
        return cls(**kwargs)


@dataclass(frozen=True)
class CatalogParams(_ParamsMixin):
    """Catalog building (scripts/build_catalog.py)."""

    match_mag_limit: float = 4.0
    """Stars with mag <= this are used for matching; fainter line endpoints are kept for drawing only."""


@dataclass(frozen=True)
class DetectionParams(_ParamsMixin):
    """Star detection (core/detection.py, §5.1)."""

    max_side: int = 1600
    """Longest image side at working resolution; larger images are downscaled."""
    hot_pixel_median_ksize: int = 3
    """Median kernel (odd) that removes hot pixels from the gray image at ORIGINAL resolution,
    before downscaling; 0 = off (§13.9). After downscaling it would also erase small stars."""
    bg_ksize: int = 51
    """Median-blur kernel size (odd) for background estimation."""
    denoise_sigma: float = 1.0
    """Gaussian sigma (working px) for denoising."""
    threshold_method: Literal["mad", "otsu", "adaptive"] = "mad"
    """Threshold method."""
    k_mad: float = 5.0
    """MAD threshold: median + k_mad * max(1.4826 * MAD, min_noise_sigma)."""
    min_noise_sigma: float = 0.3
    """Floor of the noise estimate in gray levels (§13.9). Rounding to 8 bits alone gives
    1/sqrt(12) = 0.29; on very smooth skies MAD drops to 0 and the threshold would collapse."""
    adaptive_block_size: int = 51
    """Neighbourhood size (odd) for the 'adaptive' method."""
    adaptive_c: float = -5.0
    """Constant subtracted from the local mean in the 'adaptive' method (negative = stricter)."""
    min_area: int = 2
    """Minimum component area (working px)."""
    max_area_frac: float = 0.002
    """Maximum component area as a fraction of the image area."""
    max_elongation: float = 3.0
    """Maximum major/minor axis ratio from second moments (rejects trails)."""
    saturation_level: float = 250.0
    """Peak gray value at or above which a star is flagged saturated."""
    top_n: int = 40
    """Number of brightest stars kept. A phone's main camera sees about 40 stars down to m = 4,
    the depth of the templates (§13.10)."""


@dataclass(frozen=True)
class ScoreParams(_ParamsMixin):
    """Weighted score, confidence and 'unknown' decision (core/scoring.py, §5.4)."""

    w_inliers: float = 0.4
    """w1: inlier fraction n/M (matched / use_for_matching template stars; §13.6)."""
    w_residual: float = 0.5
    """w2: 1 - mean residual / r."""
    w_brightness: float = 0.1
    """w3: max(0, Spearman rho) between image flux and -mag."""
    w_votes: float = 0.0
    """w4: normalised triangle votes (0 per notebooks/FINDINGS.md: votes favour large templates)."""
    min_matches_for_corr: int = 3
    """Spearman rho is taken as 0 with fewer matches than this."""
    margin_scale: float = 0.2
    """m in conf = S1 * min(1, (S1 - S2) / m)."""
    min_inliers: int = 5
    """Below this many inliers the result is 'unknown' (§13.8)."""
    min_score: float = 0.77
    """Below this best score the result is 'unknown'."""
    small_template: int = 5
    """Templates with at most this many match stars use `min_score_small` (only Cassiopeia; §13.11)."""
    min_score_small: float = 0.88
    """Stricter `min_score` for small templates: matching all 5 stars already earns the full inlier
    term, so chance matches score up to 0.876 (true ones: median 0.985; §13.11)."""
    n_candidates: int = 3
    """Number of candidates reported."""
    rank_eligible_first: bool = True
    """Candidates that would be accepted rank above those that would be 'unknown', then those with
    min_inliers matches, then by S; the confidence margin ignores rivals below min_inliers (§13.11).
    False = rank by S alone (literal §5.4): a 3-star fit can then block the right constellation."""


@dataclass(frozen=True)
class MatchParams(_ParamsMixin):
    """Triangle matching, hypothesis verification and recentering (§5.2, §5.3, §13)."""

    enabled_constellations: tuple[str, ...] | None = None
    """Abbreviations to match against; None = all constellations in the catalog."""
    # --- triangle invariants (core/triangles.py) ---
    min_angle_deg: float = 10.0
    """Triangles whose smallest interior angle is below this are discarded (near-collinear)."""
    ambiguity_tol: float = 0.02
    """If (L2-L1)/L3 or (L3-L2)/L3 is below this, all ambiguous vertex orderings are hypothesised."""
    min_side_px: float = 30.0
    """Image triangles whose shortest side (working-resolution px) is below this are discarded (§13.2)."""
    # --- hypotheses ---
    invariant_tol: float = 0.02
    """KD-tree query radius in invariant space (spec 0.015; 0.02 per notebooks/FINDINGS.md, user-approved)."""
    max_hypotheses: int = 300
    """Best hypotheses kept per constellation (by invariant distance)."""
    # --- verification ---
    r_min_px: float = 3.0
    """Minimum match radius in image px."""
    r_frac: float = 0.04
    """Final match radius as a fraction of the projected template diameter."""
    r_frac_coarse: float = 0.08
    """Coarse pre-verification radius fraction, before recentering (§13.1)."""
    recenter_top_k: int = 20
    """Hypotheses per constellation that get recentered (§13.1, §13.10)."""
    recenter_iters: int = 2
    """Recentering iterations (§13.1)."""
    score: ScoreParams = field(default_factory=ScoreParams)
    """Scoring parameters."""


@dataclass(frozen=True)
class RenderParams(_ParamsMixin):
    """Drawing the result on the image (core/render.py, §5.5). Colours are BGR."""

    line_color: tuple[int, int, int] = (255, 200, 80)
    line_thickness: int = 2
    ring_color: tuple[int, int, int] = (80, 220, 80)
    ring_radius_px: int = 12
    ring_thickness: int = 2
    label_color: tuple[int, int, int] = (255, 255, 255)
    label_bg_color: tuple[int, int, int] = (0, 0, 0)
    font_scale: float = 1.0
    font_thickness: int = 2
    show_star_names: bool = False
    star_name_color: tuple[int, int, int] = (200, 200, 200)
    star_name_font_scale: float = 0.6
    scale_with_image: bool = True
    """If True, thicknesses / radii / font sizes scale with the image's long side (reference 1600 px)."""


@dataclass(frozen=True)
class PipelineParams(_ParamsMixin):
    """Everything core.pipeline.run needs."""

    detection: DetectionParams = field(default_factory=DetectionParams)
    match: MatchParams = field(default_factory=MatchParams)
    render: RenderParams = field(default_factory=RenderParams)
