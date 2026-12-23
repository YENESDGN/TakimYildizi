"""Generate a synthetic image set into data/synthetic/ (docs/IDE_PROMPT.md §6).

For each enabled constellation, ``--n-per-class`` night-sky images
(make_point_set with noise_px=0 -> render_star_field), plus ``--n-empty``
random "empty field" images. Writes:
  <name>.png, <name>.json (truth incl. render parameters), labels.csv, params.json
Every image has its own RNG spawned from --seed, so the set is reproducible.

Usage:
    python scripts/make_synthetic.py --n-per-class 10 --seed 0 [--n-empty 20] [--drop-mode maglimit]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from core.catalog import DEFAULT_CATALOG_PATH, load_catalog
from core.synthetic import make_point_set, make_random_point_set, render_star_field

ROOT = Path(__file__).resolve().parents[1]


def draw_render_params(rng: np.random.Generator, args) -> dict:
    """Per-image render parameters, drawn here so they are recorded in the truth file."""
    return {
        "psf_sigma": float(rng.uniform(*args.psf_sigma)),
        "bg_level": float(rng.uniform(*args.bg_level)),
        "bg_gradient": float(rng.uniform(*args.bg_gradient)),
        "noise_sigma": float(rng.uniform(*args.noise_sigma)),
        "hot_pixels": int(args.hot_pixels),
        "trails": int(rng.random() < args.trail_prob),
        "saturation": True,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n-per-class", type=int, default=10)
    ap.add_argument("--n-empty", type=int, default=None, help="default: 2 x n-per-class")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "synthetic")
    ap.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG_PATH)
    ap.add_argument("--image-size", type=int, nargs=2, default=(1600, 1067), metavar=("W", "H"))
    ap.add_argument("--drop-frac", type=float, default=0.2)
    ap.add_argument("--extra-frac", type=float, default=0.3)
    ap.add_argument("--drop-mode", choices=("random", "faintest", "maglimit"), default="maglimit",
                    help="which template stars are missing (core.synthetic.make_point_set)")
    ap.add_argument("--psf-sigma", type=float, nargs=2, default=(1.0, 2.0))
    ap.add_argument("--bg-level", type=float, nargs=2, default=(15.0, 45.0))
    ap.add_argument("--bg-gradient", type=float, nargs=2, default=(0.0, 40.0))
    ap.add_argument("--noise-sigma", type=float, nargs=2, default=(2.0, 5.0))
    ap.add_argument("--hot-pixels", type=int, default=30)
    ap.add_argument("--trail-prob", type=float, default=0.2, help="probability of one aircraft/satellite trail")
    args = ap.parse_args(argv)
    n_empty = 2 * args.n_per_class if args.n_empty is None else args.n_empty
    size = tuple(args.image_size)

    catalog = load_catalog(args.catalog)
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(c.abbr, i) for c in catalog for i in range(args.n_per_class)] + [(None, i) for i in range(n_empty)]
    rngs = [np.random.default_rng(s) for s in np.random.SeedSequence(args.seed).spawn(len(jobs))]

    rows = []
    for (abbr, i), rng in zip(jobs, rngs):
        if abbr is None:
            name = f"empty_{i:03d}"
            stars, truth = make_random_point_set(rng, image_size=size)
        else:
            name = f"{abbr}_{i:03d}"
            stars, truth = make_point_set(catalog[abbr], rng, noise_px=0.0, drop_frac=args.drop_frac,
                                          extra_frac=args.extra_frac, image_size=size, drop_mode=args.drop_mode)
        rp = draw_render_params(rng, args)
        img = render_star_field(stars, size, rng, psf_sigma=rp["psf_sigma"], bg_gradient=rp["bg_gradient"],
                                noise_sigma=rp["noise_sigma"], hot_pixels=rp["hot_pixels"],
                                saturation=rp["saturation"], bg_level=rp["bg_level"], trails=rp["trails"])
        truth["render"] = rp
        cv2.imwrite(str(args.out / f"{name}.png"), img)
        (args.out / f"{name}.json").write_text(json.dumps(truth, indent=1) + "\n", encoding="utf-8")
        rows.append({"filename": f"{name}.png", "true_abbr": abbr or "none", "truth": f"{name}.json"})

    with open(args.out / "labels.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=["filename", "true_abbr", "truth"])
        wr.writeheader()
        wr.writerows(rows)
    params = {k: (list(v) if isinstance(v, tuple) else str(v) if isinstance(v, Path) else v)
              for k, v in vars(args).items()} | {"n_empty": n_empty}
    (args.out / "params.json").write_text(json.dumps(params, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {len(rows)} images ({len(rows) - n_empty} constellation, {n_empty} empty) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
