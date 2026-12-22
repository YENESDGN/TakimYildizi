"""Drawing a recognition result on the image (docs/IDE_PROMPT.md §5.5, §13.1).

All line endpoints (faint ones included) are re-projected about the match's
tangent point and mapped with the same similarity transform the matcher used.
OpenCV's Hershey fonts are ASCII-only, so on-image labels use an ASCII fold of
the Turkish name (e.g. "Avci"); the web UI shows the proper name.
"""

from __future__ import annotations

import cv2
import numpy as np

from core.catalog import Catalog
from core.config import RenderParams
from core.matching import apply_transform
from core.models import MatchResult

_ASCII_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")


def ascii_fold(text: str) -> str:
    return text.translate(_ASCII_FOLD)


def project_template(match: MatchResult, catalog: Catalog) -> np.ndarray | None:
    """(N, 2) image px of all stars of the recognised template, or None if not recognised."""
    if match.status != "ok" or match.abbr is None or match.transform is None:
        return None
    con = catalog[match.abbr]
    tpl = (con.project(match.tangent_ra_deg, match.tangent_dec_deg)
           if match.tangent_ra_deg is not None else con.xy)
    return apply_transform(np.array(match.transform, float), tpl)


def project_lines(match: MatchResult, catalog: Catalog) -> list[list[float]]:
    """Constellation lines in image px: [[x1, y1, x2, y2], ...] (empty if not recognised)."""
    pts = project_template(match, catalog)
    if pts is None:
        return []
    con = catalog[match.abbr]
    return [[float(pts[a, 0]), float(pts[a, 1]), float(pts[b, 0]), float(pts[b, 1])] for a, b in con.lines]


def _label(img, text, org, p: RenderParams, f: float) -> None:
    scale, thick = p.font_scale * f, max(1, round(p.font_thickness * f))
    (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    x, y = org
    pad = max(2, round(6 * f))
    cv2.rectangle(img, (x - pad, y - th - pad), (x + tw + pad, y + base + pad), p.label_bg_color, -1)
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, p.label_color, thick, cv2.LINE_AA)


def render_result(image_bgr: np.ndarray, match: MatchResult, catalog: Catalog, params: RenderParams) -> np.ndarray:
    """Return a copy of the image with lines, rings on matched stars and a corner label."""
    img = image_bgr.copy()
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    h, w = img.shape[:2]
    f = max(h, w) / 1600.0 if params.scale_with_image else 1.0
    lt, rr, rt = max(1, round(params.line_thickness * f)), max(2, round(params.ring_radius_px * f)), max(1, round(params.ring_thickness * f))
    margin = round(20 * f) + round(30 * params.font_scale * f)

    pts = project_template(match, catalog)
    if pts is None:
        _label(img, "Taninamadi", (round(20 * f), margin), params, f)
        return img

    con = catalog[match.abbr]
    shift = 4  # sub-pixel drawing
    to_i = lambda p: (int(round(p[0] * (1 << shift))), int(round(p[1] * (1 << shift))))
    for a, b in con.lines:
        if np.all(np.isfinite(pts[[a, b]])):
            cv2.line(img, to_i(pts[a]), to_i(pts[b]), params.line_color, lt, cv2.LINE_AA, shift)
    for m in match.matches:
        cv2.circle(img, to_i(pts[m["template_idx"]]), rr << shift, params.ring_color, rt, cv2.LINE_AA, shift)
    if params.show_star_names:
        for i, s in enumerate(con.stars):
            if s.name and np.all(np.isfinite(pts[i])):
                org = (int(pts[i, 0] + rr + 2), int(pts[i, 1] - rr - 2))
                cv2.putText(img, ascii_fold(s.name), org, cv2.FONT_HERSHEY_SIMPLEX,
                            params.star_name_font_scale * f, params.star_name_color,
                            max(1, round(f)), cv2.LINE_AA)
    _label(img, f"{ascii_fold(con.name_tr)}  %{round(100 * match.confidence)}", (round(20 * f), margin), params, f)
    return img
