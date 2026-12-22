"""End-to-end call: image -> detection -> recognition (docs/IDE_PROMPT.md §4)."""

from __future__ import annotations

import time

import numpy as np

from core.catalog import Catalog
from core.config import PipelineParams
from core.detection import detect_stars
from core.matching import recognize
from core.models import DetectionResult, MatchResult


def run(image_bgr: np.ndarray, catalog: Catalog, params: PipelineParams,
        debug: bool = False) -> tuple[DetectionResult, MatchResult]:
    """Detect stars and recognise the constellation.

    The optical axis is assumed at the image centre (§13.1/§13.3): ``recognize``
    gets the original image size and the detection's working scale.
    ``MatchResult.timing_ms`` gains 'detection' and 'pipeline_total'.
    """
    t0 = time.perf_counter()
    det = detect_stars(image_bgr, params.detection, debug=debug)
    t_det = (time.perf_counter() - t0) * 1e3
    h, w = image_bgr.shape[:2]
    match = recognize(det.stars, catalog, params.match, image_size=(w, h), scale=det.scale)
    match.timing_ms = {"detection": t_det, **match.timing_ms,
                       "pipeline_total": (time.perf_counter() - t0) * 1e3}
    return det, match
