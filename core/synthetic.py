"""Synthetic test data (docs/IDE_PROMPT.md §6).

Physical camera model (user-approved, see docs/HANDOFF.md changelog): the
camera looks at a tangent point T on the sky; star positions are the gnomonic
projection about T, rotated and scaled, with T at the image centre. Where the
constellation appears in the frame is therefore set by the angular offset
between T and the constellation centre, which also produces the realistic
off-axis distortion that recentering (§13.1) corrects.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from core.catalog import Constellation, gnomonic_unproject
from core.matching import apply_transform, diameter, image_center
from core.models import Star


def _rotation(theta_deg: float) -> np.ndarray:
    t = np.radians(theta_deg)
    return np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])


def _angular_distance_deg(ra1, dec1, ra2, dec2) -> float:
    r1, d1, r2, d2 = map(np.radians, (ra1, dec1, ra2, dec2))
    c = np.sin(d1) * np.sin(d2) + np.cos(d1) * np.cos(d2) * np.cos(r1 - r2)
    return float(np.degrees(np.arccos(np.clip(c, -1.0, 1.0))))


def _stars_from(xy: np.ndarray, mags: np.ndarray, rng: np.random.Generator,
                flux_zero_point: float, flux_noise: float, psf_sigma: float,
                saturation_level: float) -> list[Star]:
    """Point-like Star records with flux ~ 10^(-0.4 m), log-normal noise; peak/area from a Gaussian PSF."""
    flux = flux_zero_point * 10.0 ** (-0.4 * mags) * np.exp(rng.normal(0.0, flux_noise, len(mags)))
    peak_raw = flux / (2.0 * np.pi * psf_sigma**2)
    peak = np.minimum(peak_raw, 255.0)
    area = np.maximum(1, np.round(2.0 * np.pi * psf_sigma**2 * np.log(np.maximum(peak_raw / 5.0, 1.0)))).astype(int)
    return [Star(float(x), float(y), float(f), int(a), float(p), bool(p >= saturation_level))
            for (x, y), f, a, p in zip(xy, flux, area, peak)]


def make_point_set(template: Constellation, rng: np.random.Generator,
                   rotation_deg: float | None = None, scale_px: float | None = None,
                   noise_px: float = 0.5, drop_frac: float = 0.2, extra_frac: float = 0.3,
                   image_size: tuple[int, int] = (1600, 1067), *,
                   offset_deg: float | None = None,
                   scale_frac_range: tuple[float, float] = (0.3, 0.8),
                   margin_px: float = 20.0,
                   extra_mag_range: tuple[float, float] = (-1.0, 4.5),
                   flux_zero_point: float = 2.0e4, flux_noise: float = 0.3,
                   psf_sigma: float = 1.5, saturation_level: float = 250.0,
                   drop_mode: str = "random",
                   mag_limit_range: tuple[float, float] = (3.5, 4.5),
                   ) -> tuple[list[Star], dict[str, Any]]:
    """Simulate the detected stars of a photo of ``template``.

    Uses the template's use_for_matching stars. Parameters left as None are drawn from ``rng``:
      rotation_deg: image rotation, uniform [0, 360).
      scale_px: template diameter in px (centre projection), uniform
        ``scale_frac_range`` x min(width, height).
      offset_deg: angular distance between the optical axis and the constellation
        centre. If None, a random in-frame position is drawn for the constellation
        and the offset follows from it; if given, the direction is random.
    drop_frac: fraction of real stars removed (round(drop_frac * M)).
    drop_mode: "random" (any star, default), "faintest" (faintest first, §13.7) or
      "maglimit" (§13.8): a limiting magnitude is drawn uniformly from ``mag_limit_range``
      and every fainter template star is missing, as in a real photo; drop_frac is ignored.
    extra_frac: fake points (planets / aircraft) added, round(extra_frac * M), uniform in the frame.
    Real stars falling outside the frame are removed as well.

    Returns (stars sorted by flux desc, truth). ``truth["star_template_idx"][i]``
    is the index into ``template.stars`` of returned star i, or -1 for a fake.
    """
    w, h = image_size
    mi = template.match_idx
    m_count = len(mi)
    c_ra, c_dec = template.center_ra_deg, template.center_dec_deg
    diam_deg = diameter(template.xy[mi])

    rot = float(rng.uniform(0.0, 360.0)) if rotation_deg is None else float(rotation_deg)
    R = _rotation(rot)
    # Rotated template bounding box for a 1-px diameter; caps a random scale so the template fits.
    unit = template.xy[mi] @ R.T / diam_deg
    box_min, box_max = unit.min(0), unit.max(0)
    if scale_px is None:
        fit = min((w - 1 - 2 * margin_px) / (box_max[0] - box_min[0]),
                  (h - 1 - 2 * margin_px) / (box_max[1] - box_min[1]))
        scale = float(min(rng.uniform(*scale_frac_range) * min(w, h), fit))
    else:
        scale = float(scale_px)
    ppd = scale / diam_deg
    centre_px = image_center(image_size)

    if offset_deg is None:
        # Random in-frame position of the bounding box; the tangent point follows from it.
        lo, hi = scale * box_min, scale * box_max
        free = np.array([w - 1, h - 1]) - 2 * margin_px - (hi - lo)
        corner = margin_px + np.where(free > 0, rng.uniform(0, 1, 2) * np.maximum(free, 0), free / 2)
        target = corner - lo                                       # constellation-centre pixel
        u = np.linalg.solve(ppd * R, target - centre_px)           # its template offset (deg)
    else:
        phi = rng.uniform(0.0, 2.0 * np.pi)
        rho = np.degrees(np.tan(np.radians(offset_deg)))
        u = rho * np.array([np.cos(phi), np.sin(phi)])
    t_ra, t_dec = gnomonic_unproject(-u[0], -u[1], c_ra, c_dec)
    t_ra, t_dec = float(t_ra), float(t_dec)

    A = np.hstack([ppd * R, centre_px[:, None]])          # template(about T) -> image
    true_xy = apply_transform(A, template.project(t_ra, t_dec)[mi])

    inside = ((true_xy[:, 0] >= 0) & (true_xy[:, 0] <= w - 1) &
              (true_xy[:, 1] >= 0) & (true_xy[:, 1] <= h - 1) & np.all(np.isfinite(true_xy), axis=1))
    if drop_mode not in ("random", "faintest", "maglimit"):
        raise ValueError(f"unknown drop_mode {drop_mode!r}")
    keep = np.ones(m_count, bool)
    mag_limit = None
    if drop_mode == "maglimit":
        mag_limit = float(rng.uniform(*mag_limit_range))
        keep = template.mags[mi] <= mag_limit
        n_drop = int((~keep).sum())
        drop_frac = n_drop / m_count
    else:
        n_drop = int(round(drop_frac * m_count))
        if n_drop and drop_mode == "random":
            keep[rng.choice(m_count, size=min(n_drop, m_count), replace=False)] = False
        elif n_drop:
            keep[np.argsort(-template.mags[mi], kind="stable")[:n_drop]] = False
    keep &= inside
    real_rows = np.flatnonzero(keep)
    real_xy = true_xy[real_rows] + rng.normal(0.0, noise_px, (len(real_rows), 2))
    real_mags = template.mags[mi][real_rows]

    n_extra = int(round(extra_frac * m_count))
    fake_xy = np.column_stack([rng.uniform(0, w - 1, n_extra), rng.uniform(0, h - 1, n_extra)])
    fake_mags = rng.uniform(*extra_mag_range, n_extra)

    all_xy = np.vstack([real_xy, fake_xy])
    all_true = np.vstack([true_xy[real_rows], fake_xy])
    tmpl_idx = np.concatenate([mi[real_rows], -np.ones(n_extra, int)])
    all_mags = np.concatenate([real_mags, fake_mags])
    stars = _stars_from(all_xy, all_mags, rng,
                        flux_zero_point, flux_noise, psf_sigma, saturation_level)
    order = sorted(range(len(stars)), key=lambda i: (-stars[i].flux, -stars[i].area))
    stars = [stars[i] for i in order]

    truth = {
        "abbr": template.abbr,
        "image_size": [int(w), int(h)],
        "rotation_deg": rot,
        "scale_px": scale,
        "px_per_deg": float(ppd),
        "offset_deg": _angular_distance_deg(t_ra, t_dec, c_ra, c_dec),
        "tangent_ra_deg": t_ra,
        "tangent_dec_deg": t_dec,
        "transform": A.tolist(),
        "noise_px": float(noise_px),
        "drop_frac": float(drop_frac),
        "extra_frac": float(extra_frac),
        "drop_mode": drop_mode,
        "mag_limit": mag_limit,
        "n_real": int(len(real_rows)),
        "n_fake": int(n_extra),
        "n_dropped": int(n_drop),
        "n_outside": int((~inside).sum()),
        "star_template_idx": [int(tmpl_idx[i]) for i in order],
        "true_xy": [[float(all_true[i, 0]), float(all_true[i, 1])] for i in order],
        "mags": [float(all_mags[i]) for i in order],
    }
    return stars, truth


def make_random_point_set(rng: np.random.Generator, n_stars: int | None = None,
                          image_size: tuple[int, int] = (1600, 1067), *,
                          n_range: tuple[int, int] = (8, 25),
                          mag_range: tuple[float, float] = (-1.0, 4.5),
                          flux_zero_point: float = 2.0e4, flux_noise: float = 0.3,
                          psf_sigma: float = 1.5, saturation_level: float = 250.0,
                          ) -> tuple[list[Star], dict[str, Any]]:
    """'Empty field': uniformly random points, no constellation (for the 'unknown' rate)."""
    w, h = image_size
    n = int(rng.integers(n_range[0], n_range[1] + 1)) if n_stars is None else int(n_stars)
    xy = np.column_stack([rng.uniform(0, w - 1, n), rng.uniform(0, h - 1, n)])
    mags = rng.uniform(*mag_range, n)
    stars = _stars_from(xy, mags, rng, flux_zero_point, flux_noise, psf_sigma, saturation_level)
    order = sorted(range(n), key=lambda i: (-stars[i].flux, -stars[i].area))
    stars = [stars[i] for i in order]
    truth = {
        "abbr": None,
        "image_size": [int(w), int(h)],
        "n_real": 0,
        "n_fake": n,
        "star_template_idx": [-1] * n,
        "true_xy": [[float(xy[i, 0]), float(xy[i, 1])] for i in order],
        "mags": [float(mags[i]) for i in order],
    }
    return stars, truth


def _range(v, rng: np.random.Generator) -> float:
    """A scalar, or a (lo, hi) range drawn uniformly."""
    if isinstance(v, (tuple, list)):
        return float(rng.uniform(v[0], v[1]))
    return float(v)


def render_star_field(stars: list[Star], image_size: tuple[int, int], rng: np.random.Generator,
                      psf_sigma: float | tuple[float, float] = (1.0, 2.0),
                      bg_gradient: float | tuple[float, float] = (0.0, 40.0),
                      noise_sigma: float | tuple[float, float] = (2.0, 5.0),
                      hot_pixels: int = 30,
                      saturation: bool = True, *,
                      bg_level: float | tuple[float, float] = (15.0, 45.0),
                      hot_pixel_value: tuple[float, float] = (150.0, 255.0),
                      trails: int = 0, trail_brightness: tuple[float, float] = (40.0, 120.0),
                      psf_radius_sigmas: float = 5.0) -> np.ndarray:
    """Render point sources to an 8-bit BGR night-sky image.

    Each star is a Gaussian PSF whose integral equals ``Star.flux`` (gray levels),
    centred at (Star.x, Star.y) in pixel-centre coordinates (same convention as
    make_point_set, i.e. optical axis = image centre). Scalars are used as given;
    (lo, hi) tuples are drawn once per image from ``rng``.
      bg_level: sky level; bg_gradient: linear gradient amplitude across the frame
      (random direction); noise_sigma: Gaussian noise; hot_pixels: single-pixel
      defects; trails: straight aircraft / satellite streaks.
      saturation: True -> values clip at 255 (saturated cores); False -> fluxes are
      scaled down so the brightest peak stays below 250.
    """
    w, h = image_size
    sigma = _range(psf_sigma, rng)
    img = np.full((h, w), _range(bg_level, rng), np.float64)
    amp, ang = _range(bg_gradient, rng), rng.uniform(0, 2 * np.pi)
    yy, xx = np.mgrid[0:h, 0:w]
    u = ((xx - w / 2) * np.cos(ang) + (yy - h / 2) * np.sin(ang)) / max(w, h)
    img += amp * u

    flux = np.array([s.flux for s in stars], float)
    if not saturation and len(flux):
        peak_max = flux.max() / (2 * np.pi * sigma**2)
        if peak_max > 0:
            flux = flux * min(1.0, 240.0 / peak_max)
    rad = int(np.ceil(psf_radius_sigmas * sigma))
    for s, f in zip(stars, flux):
        x0, y0 = int(round(s.x)), int(round(s.y))
        xa, xb = max(0, x0 - rad), min(w, x0 + rad + 1)
        ya, yb = max(0, y0 - rad), min(h, y0 + rad + 1)
        if xa >= xb or ya >= yb:
            continue
        gx = np.exp(-((np.arange(xa, xb) - s.x) ** 2) / (2 * sigma**2))
        gy = np.exp(-((np.arange(ya, yb) - s.y) ** 2) / (2 * sigma**2))
        img[ya:yb, xa:xb] += f / (2 * np.pi * sigma**2) * np.outer(gy, gx)

    for _ in range(int(trails)):
        p0 = (int(rng.uniform(0, w)), int(rng.uniform(0, h)))
        p1 = (int(rng.uniform(0, w)), int(rng.uniform(0, h)))
        layer = np.zeros((h, w), np.float32)
        cv2.line(layer, p0, p1, _range(trail_brightness, rng), 2, cv2.LINE_AA)
        img += layer

    img += rng.normal(0.0, _range(noise_sigma, rng), img.shape)
    if hot_pixels:
        hy, hx = rng.integers(0, h, hot_pixels), rng.integers(0, w, hot_pixels)
        img[hy, hx] = rng.uniform(*hot_pixel_value, hot_pixels)
    gray = np.clip(np.round(img), 0, 255).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
