"""Real-sky phone photo simulator shared by the evaluation notebook (same code as 03, sections 1 and 4).

Every HYG star inside the frame is projected through a phone camera and drawn into a 12 MP JPEG.
Needs data/raw/hygdata_v41.csv (scripts/download_data.py).
"""

import multiprocessing as mp
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from core.catalog import gnomonic_project, gnomonic_unproject, load_catalog
from core.matching import apply_transform, image_center

ROOT = Path(__file__).resolve().parents[1]
FULL, Q = (4000, 3000), 2.5
"""Photo size (px) and full / working resolution ratio."""
CAMS = {"gece modu": dict(noise=(0.3, 1.2), corr=2.0, hot=(0, 10), q=90, bg=(4, 25), grad=(0, 25)),
        "siyah gökyüzü": dict(noise=(0.0, 0.25), corr=2.0, hot=(0, 10), q=88, bg=(0, 8), grad=(0, 10)),
        "ham benzeri": dict(noise=(4.0, 9.0), corr=0.0, hot=(60, 200), q=95, bg=(15, 45), grad=(0, 40))}
"""Camera conditions: noise (gray levels), its correlation (px), hot pixels, JPEG quality, sky level, gradient."""

catalog = load_catalog(ROOT / "data" / "catalog.json")
_hyg = pd.read_csv(ROOT / "data" / "raw" / "hygdata_v41.csv", usecols=["mag", "rarad", "decrad"])
_hyg = _hyg[(_hyg.mag <= 6.5) & (_hyg.mag > -20)]                 # without the Sun
RA, DEC, MAG = np.degrees(_hyg.rarad.values), np.degrees(_hyg.decrad.values), _hyg.mag.values


def px_per_deg(f_eq, size):
    """35 mm equivalent focal length -> px per degree at the image centre."""
    return f_eq * np.hypot(*size) / 43.27 * np.pi / 180


def aim(rng, size, f_eq, target=None, offset=0.25):
    """Randomly rolled camera; the target sits at most `offset` x frame away from the centre."""
    th = rng.uniform(0, 2 * np.pi)
    A = np.hstack([px_per_deg(f_eq, size) * np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]),
                   image_center(size)[:, None]])
    if target is None:                                            # sky visible from Türkiye (dec > -30 deg)
        ra, dec = rng.uniform(0, 360), np.degrees(np.arcsin(rng.uniform(-0.5, 1.0)))
    else:
        px = image_center(size) + rng.uniform(-offset, offset, 2) * np.array(size)
        u, con = np.linalg.solve(A[:, :2], px - A[:, 2]), catalog[target]
        ra, dec = gnomonic_unproject(-u[0], -u[1], con.center_ra_deg, con.center_dec_deg)
    return dict(A=A, ra=float(ra), dec=float(dec), size=size, target=target, k=0.0)


def to_px(cam, ra, dec):
    x, y = gnomonic_project(ra, dec, cam["ra"], cam["dec"])
    p, c = apply_transform(cam["A"], np.column_stack([x, y])), image_center(cam["size"])
    d = p - c                                                     # k: small radial lens distortion
    return c + d * (1 + cam["k"] * (d ** 2).sum(-1, keepdims=True) / (c ** 2).sum())


def inside(cam, p):
    with np.errstate(invalid="ignore"):
        return np.isfinite(p).all(1) & (p >= 0).all(1) & (p[:, 0] <= cam["size"][0] - 1) & (p[:, 1] <= cam["size"][1] - 1)


def template_px(cam, con):
    return to_px(cam, con.radec[con.match_idx, 0], con.radec[con.match_idx, 1])


def camera(rng, size, f_eq, target):
    """A camera aimed at `target`; without a target, a frame with < 4 template stars of every constellation."""
    while True:
        cam = aim(rng, size, f_eq * rng.uniform(0.92, 1.08), target)
        if target or max(inside(cam, template_px(cam, c)).sum() for c in catalog) < 4:
            return cam


def geometry_ok(cam, r):
    """Is the recognised template really where it was found? (median error < 3% of its diameter)"""
    con = catalog[r.abbr]
    p = template_px(cam, con)
    ok = np.isfinite(p).all(1)
    if ok.sum() < 3:
        return False
    q = apply_transform(np.array(r.transform), con.project(r.tangent_ra_deg, r.tangent_dec_deg)[con.match_idx])
    diam = np.linalg.norm(p[ok][:, None] - p[ok][None], axis=-1).max()
    return bool(np.median(np.linalg.norm(q - p, axis=1)[ok]) < 0.03 * diam)


def photo(seed, target, f, kind):
    """12 MP grayscale JPEG of the real sky and the camera that took it."""
    rng, c, (W, H) = np.random.default_rng(seed), CAMS[kind], FULL
    cam = camera(rng, FULL, f, target)
    cam["k"] = float(rng.uniform(-0.015, 0.015))
    E = 10 ** rng.uniform(np.log10(6e2), 4.0) * Q * Q             # flux of a magnitude 0 star
    sig = rng.uniform(0.6, 1.0) * Q                               # PSF
    p = to_px(cam, RA, DEC)
    ins = inside(cam, p)
    p, mg, n_f = p[ins], MAG[ins], int(rng.poisson(1.0))          # n_f: planets / aircraft lights
    p = np.vstack([p, np.column_stack([rng.uniform(0, W, n_f), rng.uniform(0, H, n_f)])])
    fl = np.r_[E * 10 ** (-0.4 * mg) * np.exp(rng.normal(0, 0.15, len(mg))), E * 10 ** (-0.4 * rng.uniform(-2, 3, n_f))]
    th, amp = rng.uniform(0, 2 * np.pi), rng.uniform(*c["grad"])
    img = (rng.uniform(*c["bg"]) + amp * np.sin(th) * np.linspace(-.5, .5, H)[:, None]
           + amp * np.cos(th) * np.linspace(-.5, .5, W)[None]).astype(np.float32)
    rad = int(np.ceil(4.5 * sig))
    for (x, y), v in zip(p, fl):
        xa, xb, ya, yb = max(0, round(x) - rad), min(W, round(x) + rad + 1), max(0, round(y) - rad), min(H, round(y) + rad + 1)
        g = lambda a, b, m: np.exp(-(np.arange(a, b) - m) ** 2 / (2 * sig ** 2))
        if xa < xb and ya < yb:
            img[ya:yb, xa:xb] += (v / (2 * np.pi * sig ** 2) * np.outer(g(ya, yb, y), g(xa, xb, x))).astype(np.float32)
    n = np.empty((H, W), np.float32)
    cv2.setRNGSeed(int(seed))
    cv2.randn(n, 0, 1)
    if c["corr"]:
        n = cv2.GaussianBlur(n, (0, 0), c["corr"])
        n /= n[::8, ::8].std()
    img += np.float32(rng.uniform(*c["noise"])) * n
    k = int(rng.integers(*c["hot"]))
    img[rng.integers(0, H, k), rng.integers(0, W, k)] = rng.uniform(150, 255, k).astype(np.float32)
    jpg = cv2.imencode(".jpg", np.clip(np.round(img), 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, c["q"]])[1]
    return cv2.imdecode(jpg, cv2.IMREAD_GRAYSCALE), cam


def pmap(fn, items, chunk=2):
    """Two worker processes where fork is available, else sequential."""
    if "fork" not in mp.get_all_start_methods():
        return [fn(x) for x in items]
    with mp.get_context("fork").Pool(2) as pool:
        return pool.map(fn, items, chunksize=chunk)
