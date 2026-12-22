"""Star detection on synthetic images (docs/IDE_PROMPT.md §9, Phase 3)."""

from dataclasses import replace

import cv2
import numpy as np
import pytest
from scipy.spatial import cKDTree

from core.catalog import load_catalog
from core.config import DetectionParams
from core.detection import DEBUG_KEYS, debug_to_u8, detect_stars
from core.models import Star
from core.synthetic import make_point_set, render_star_field

BRIGHT_MAG = 3.0
MATCH_PX = 3.0


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


def _bright_recall_and_error(det, truth):
    xy = np.array(truth["true_xy"]); mags = np.array(truth["mags"])
    bright = xy[mags <= BRIGHT_MAG]
    pts = np.array([[s.x, s.y] for s in det.stars]).reshape(-1, 2)
    d, _ = cKDTree(pts).query(bright)
    return np.mean(d < MATCH_PX), d[d < MATCH_PX]


def test_bright_star_recall_and_position(catalog):
    """Recall >= 0.9 for stars with m <= 3, mean position error < 1 px (spec §9)."""
    rng = np.random.default_rng(0)
    recalls, errors = [], []
    for con in catalog:
        for _ in range(3):
            stars, truth = make_point_set(con, rng, noise_px=0.0)
            img = render_star_field(stars, tuple(truth["image_size"]), rng)
            r, e = _bright_recall_and_error(detect_stars(img, DetectionParams()), truth)
            recalls.append(r); errors.extend(e)
    print(f"\nbright recall = {np.mean(recalls):.3f}, mean position error = {np.mean(errors):.3f} px")
    assert np.mean(recalls) >= 0.9
    assert np.mean(errors) < 1.0


def test_downscaled_coordinates_are_in_original_pixels(catalog):
    """A 3200 px wide image is processed at 1600 px; positions must come back in original px."""
    rng = np.random.default_rng(1)
    stars, truth = make_point_set(catalog["Ori"], rng, noise_px=0.0, image_size=(3200, 2134), extra_frac=0.0)
    img = render_star_field(stars, (3200, 2134), rng, psf_sigma=3.0, hot_pixels=0)
    det = detect_stars(img, DetectionParams())
    assert det.scale == pytest.approx(0.5)
    r, e = _bright_recall_and_error(det, truth)
    assert r >= 0.9 and np.mean(e) < 1.5  # 1 working px = 2 original px


def test_debug_images_and_sorting(catalog):
    rng = np.random.default_rng(2)
    stars, truth = make_point_set(catalog["Cyg"], rng)
    img = render_star_field(stars, tuple(truth["image_size"]), rng)
    det = detect_stars(img, DetectionParams(), debug=True)
    assert set(det.debug) == set(DEBUG_KEYS)
    h, w = img.shape[:2]
    for k, v in det.debug.items():
        assert v.shape[:2] == (h, w), k
        assert debug_to_u8(v).dtype == np.uint8
    assert det.debug["components_overlay"].shape == (h, w, 3)
    assert set(np.unique(det.debug["mask"])) <= {0, 255}
    fl = [s.flux for s in det.stars]
    assert fl == sorted(fl, reverse=True) and len(det.stars) <= DetectionParams().top_n
    assert detect_stars(img, DetectionParams()).debug is None


def test_elongated_trail_rejected():
    img = np.full((400, 600), 20, np.uint8)
    cv2.line(img, (50, 100), (500, 300), 200, 3)                         # aircraft trail
    cv2.circle(img, (300, 50), 2, 220, -1)                               # a star
    det = detect_stars(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR), DetectionParams())
    assert len(det.stars) == 1
    assert det.stars[0].x == pytest.approx(300, abs=0.5) and det.stars[0].y == pytest.approx(50, abs=0.5)


def test_saturation_flag_and_weighted_centroid():
    rng = np.random.default_rng(3)
    bright = Star(100.3, 80.7, 3e5, 0, 0, False)   # saturates
    faint = Star(300.6, 200.2, 2e3, 0, 0, False)
    img = render_star_field([bright, faint], (400, 300), rng, psf_sigma=1.5, noise_sigma=1.0,
                            bg_gradient=0.0, hot_pixels=0, bg_level=20.0)
    det = detect_stars(img, DetectionParams())
    assert len(det.stars) >= 2          # faint noise blobs may follow; the two sources come first
    b, f = det.stars[:2]
    assert b.saturated and not f.saturated
    assert (f.x, f.y) == pytest.approx((300.6, 200.2), abs=0.15)     # sub-pixel, intensity-weighted


@pytest.mark.parametrize("method", ["mad", "otsu", "adaptive"])
def test_threshold_methods_run(method, catalog):
    rng = np.random.default_rng(4)
    stars, truth = make_point_set(catalog["UMa"], rng, noise_px=0.0)
    img = render_star_field(stars, tuple(truth["image_size"]), rng)
    det = detect_stars(img, replace(DetectionParams(), threshold_method=method))
    print(f"\n{method}: {len(det.stars)} stars")
    assert len(det.stars) > 0


def test_gray_and_16bit_input():
    rng = np.random.default_rng(5)
    img = np.zeros((600, 900), np.float64)
    img[300, 450] = 3e5
    img = cv2.GaussianBlur(img, (0, 0), 1.5) + 2000 + rng.normal(0, 30, img.shape)
    img = np.clip(img, 0, 65535).astype(np.uint16)
    det = detect_stars(img, DetectionParams())  # 16-bit gray, no colour channels
    assert len(det.stars) >= 1
    assert (det.stars[0].x, det.stars[0].y) == pytest.approx((450, 300), abs=0.3)
