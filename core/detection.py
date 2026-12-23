"""Star detection: image -> list of stars (docs/IDE_PROMPT.md §5.1).

gray -> 3x3 median against hot pixels (original resolution, §13.9) -> (downscale)
-> median background (8-bit) -> subtract -> Gaussian denoise
-> threshold (MAD / Otsu / adaptive) -> 8-connected components -> area and
elongation filters -> background-subtracted flux and intensity-weighted
centroid -> brightest ``top_n``, coordinates mapped back to ORIGINAL pixels.
"""

from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage

from core.config import DetectionParams
from core.models import DetectionResult, Star

DEBUG_KEYS = ("gray", "background", "subtracted", "denoised", "mask", "components_overlay")


def to_gray_u8(image: np.ndarray) -> np.ndarray:
    """BGR / BGRA / gray -> 8-bit gray. Non-8-bit input is min-max stretched to 0..255."""
    img = np.asarray(image)
    if img.ndim == 3:
        code = cv2.COLOR_BGRA2GRAY if img.shape[2] == 4 else cv2.COLOR_BGR2GRAY
        img = cv2.cvtColor(img, code)
    if img.dtype != np.uint8:
        img = img.astype(np.float64)
        lo, hi = float(img.min()), float(img.max())
        img = np.clip((img - lo) / max(hi - lo, 1e-12) * 255.0, 0, 255).astype(np.uint8)
    return img


def _odd(k: int, minimum: int = 3) -> int:
    k = max(int(k), minimum)
    return k if k % 2 == 1 else k + 1


def threshold_mask(denoised: np.ndarray, params: DetectionParams) -> np.ndarray:
    """Binary mask (uint8 0/255) of pixels above the detection threshold."""
    method = params.threshold_method
    if method == "mad":
        med = float(np.median(denoised))
        mad = float(np.median(np.abs(denoised - med)))
        thr = med + params.k_mad * max(1.4826 * mad, params.min_noise_sigma)
        thr = max(thr, med + float(np.finfo(np.float32).eps))  # floor disabled and MAD = 0
        return np.where(denoised > thr, 255, 0).astype(np.uint8)
    u8 = np.clip(denoised, 0, 255).astype(np.uint8)
    if method == "otsu":
        _, mask = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return mask
    if method == "adaptive":
        return cv2.adaptiveThreshold(u8, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY,
                                     _odd(params.adaptive_block_size), params.adaptive_c)
    raise ValueError(f"unknown threshold_method {method!r}")


def _component_measurements(labels: np.ndarray, n: int, weights: np.ndarray, gray: np.ndarray):
    """Per-label (1..n-1) flux, weighted centroid, elongation, peak, via bincount."""
    lab = labels.ravel()
    yy, xx = np.indices(labels.shape)
    x, y = xx.ravel().astype(np.float64), yy.ravel().astype(np.float64)
    w = weights.ravel().astype(np.float64)

    def bc(v):
        return np.bincount(lab, weights=v, minlength=n)[1:]

    area = np.bincount(lab, minlength=n)[1:].astype(np.float64)
    # geometric second moments -> elongation (+1/12: variance of a unit pixel, regularises tiny blobs)
    sx, sy = bc(x), bc(y)
    mx, my = sx / area, sy / area
    cxx = bc(x * x) / area - mx**2 + 1 / 12
    cyy = bc(y * y) / area - my**2 + 1 / 12
    cxy = bc(x * y) / area - mx * my
    tr, det = cxx + cyy, cxx * cyy - cxy**2
    disc = np.sqrt(np.maximum(tr**2 / 4 - det, 0.0))
    l1, l2 = tr / 2 + disc, np.maximum(tr / 2 - disc, 1e-12)
    elong = np.sqrt(l1 / l2)
    # background-subtracted flux and intensity-weighted centroid
    wp = np.maximum(w, 0.0)
    flux = bc(w)
    wsum = bc(wp)
    safe = wsum > 0
    cx = np.where(safe, bc(wp * x) / np.where(safe, wsum, 1), mx)
    cy = np.where(safe, bc(wp * y) / np.where(safe, wsum, 1), my)
    peak = ndimage.maximum(gray, labels, index=np.arange(1, n)) if n > 1 else np.zeros(0)
    return area, flux, cx, cy, elong, np.asarray(peak, float)


def detect_stars(image_bgr: np.ndarray, params: DetectionParams, debug: bool = False) -> DetectionResult:
    """Detect stars. Returned coordinates are in ORIGINAL image pixels (pixel-centre convention).

    Star.area is in working-resolution pixels; Star.peak is the max 8-bit gray value.
    With ``debug=True`` the result carries the intermediate images (working resolution):
    gray (u8), background (u8), subtracted (f32), denoised (f32), mask (u8 0/255),
    components_overlay (BGR u8: kept components green with rings, rejected red).
    """
    gray0 = to_gray_u8(image_bgr)
    if params.hot_pixel_median_ksize > 1:
        gray0 = cv2.medianBlur(gray0, _odd(params.hot_pixel_median_ksize))
    h0, w0 = gray0.shape
    scale = 1.0
    if max(h0, w0) > params.max_side:
        scale = params.max_side / max(h0, w0)
        gray = cv2.resize(gray0, (round(w0 * scale), round(h0 * scale)), interpolation=cv2.INTER_AREA)
    else:
        gray = gray0
    h, w = gray.shape

    background = cv2.medianBlur(gray, _odd(min(params.bg_ksize, 2 * (min(h, w) // 2) - 1)))  # 8-bit only
    subtracted = gray.astype(np.float32) - background.astype(np.float32)
    denoised = (cv2.GaussianBlur(subtracted, (0, 0), params.denoise_sigma)
                if params.denoise_sigma > 0 else subtracted.copy())
    mask = threshold_mask(denoised, params)

    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    stars: list[Star] = []
    keep = np.zeros(max(n - 1, 0), bool)
    if n > 1:
        area, flux, cx, cy, elong, peak = _component_measurements(labels, n, subtracted, gray)
        max_area = params.max_area_frac * h * w
        keep = ((area >= params.min_area) & (area <= max_area) & (elong <= params.max_elongation)
                & (flux > 0))
        idx = np.flatnonzero(keep)
        order = idx[np.lexsort((-area[idx], -flux[idx]))][: params.top_n]
        for i in order:
            # working -> original px, pixel-centre convention
            x = (cx[i] + 0.5) / scale - 0.5
            y = (cy[i] + 0.5) / scale - 0.5
            stars.append(Star(float(x), float(y), float(flux[i]), int(area[i]), float(peak[i]),
                              bool(peak[i] >= params.saturation_level)))

    dbg = None
    if debug:
        overlay = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        if n > 1:
            comp = labels > 0
            kept_px = np.isin(labels, np.flatnonzero(keep) + 1)
            overlay[comp & ~kept_px] = (0, 0, 255)
            overlay[kept_px] = (0, 255, 0)
            for s in stars:
                c = (int(round((s.x + 0.5) * scale - 0.5)), int(round((s.y + 0.5) * scale - 0.5)))
                cv2.circle(overlay, c, max(6, int(np.sqrt(s.area) * 2)), (0, 255, 255), 1, cv2.LINE_AA)
        dbg = {"gray": gray, "background": background, "subtracted": subtracted,
               "denoised": denoised.astype(np.float32), "mask": mask, "components_overlay": overlay}
    return DetectionResult(stars=stars, scale=scale, debug=dbg)


def debug_to_u8(img: np.ndarray) -> np.ndarray:
    """Display helper: stretch a float debug image to 8-bit (1st–99.8th percentile)."""
    if img.dtype == np.uint8:
        return img
    lo, hi = np.percentile(img, [1.0, 99.8])
    if hi <= lo:
        hi = lo + 1.0
    return np.clip((img - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8)
