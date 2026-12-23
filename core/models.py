"""Data contract shared by the library, API, scripts and notebooks (docs/IDE_PROMPT.md §4).

All pixel coordinates are in the ORIGINAL image resolution.
Catalog-side types live in core/catalog.py.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np


@dataclass
class Star:
    """A detected star."""

    x: float
    """Column, original px (intensity-weighted centroid)."""
    y: float
    """Row, original px (y axis points down)."""
    flux: float
    """Sum of background-subtracted intensity over the component."""
    area: int
    """Component area in working-resolution px."""
    peak: float
    """Maximum gray value in the component (0–255)."""
    saturated: bool
    """peak >= DetectionParams.saturation_level."""


@dataclass
class DetectionResult:
    stars: list[Star]
    """Sorted by flux, descending (ties: area, descending)."""
    scale: float
    """Internal downscale factor: working = original * scale (1.0 if not downscaled)."""
    debug: dict[str, np.ndarray] | None = None
    """With debug=True: gray, background, subtracted, denoised, mask, components_overlay."""


@dataclass
class MatchResult:
    status: Literal["ok", "unknown"]
    abbr: str | None
    """Recognised constellation, or None when status == 'unknown'."""
    confidence: float
    score: float
    """Best weighted score S1."""
    breakdown: dict[str, float]
    """Keys: weighted_inliers, residual, brightness_corr, votes."""
    transform: list[list[float]] | None
    """2x3 similarity, template (projected about the tangent point) -> image px."""
    matches: list[dict[str, Any]]
    """[{template_idx, star_idx, residual_px}]; template_idx indexes Constellation.stars."""
    candidates: list[dict[str, Any]]
    """Top candidates [{abbr, score, n_inliers, min_score}], best first (returned also when 'unknown').
    Not always sorted by score: candidates that can be accepted come first (§13.11)."""
    n_detected: int
    n_inliers: int
    timing_ms: dict[str, float] = field(default_factory=dict)
    tangent_ra_deg: float | None = None
    """RA of the gnomonic projection centre the transform refers to (§13.1)."""
    tangent_dec_deg: float | None = None
    """Dec of the gnomonic projection centre the transform refers to (§13.1)."""

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)
