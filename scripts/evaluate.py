"""End-to-end evaluation -> results/eval_<set>.csv + results/eval_<set>_params.json (docs/IDE_PROMPT.md §8).

  --set synthetic : images from data/synthetic/ (regenerated with make_synthetic
                    when missing or generated with another seed / size)
  --set real      : data/samples/real/labels.csv (filename,true_abbr,source,notes)
  --set all       : both

Usage:
    python scripts/evaluate.py --set synthetic --seed 0 [--n-per-class 10] [--params p.json] [--out results/]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree

from core.catalog import DEFAULT_CATALOG_PATH, load_catalog
from core.config import PipelineParams
from core.pipeline import run

ROOT = Path(__file__).resolve().parents[1]
SYN_DIR = ROOT / "data" / "synthetic"
REAL_DIR = ROOT / "data" / "samples" / "real"
DET_MATCH_PX = 3.0
BRIGHT_MAG = 3.0

COLUMNS = [
    "image", "set", "true_abbr", "pred_abbr", "status", "correct", "in_top3", "confidence", "score",
    "weighted_inliers", "residual", "brightness_corr", "votes", "n_detected", "n_inliers", "runtime_ms",
    "candidates",
    # synthetic generation parameters
    "rotation", "scale", "offset_deg", "noise_px", "drop_frac", "extra_frac", "drop_mode",
    "psf_sigma", "noise_sigma", "hot_pixels", "trails",
    # detection quality vs synthetic truth
    "det_precision", "det_recall", "det_recall_bright", "det_pos_err_px",
]

_WORKER: dict = {}


def _init_worker(catalog_path: str, params_dict: dict) -> None:
    _WORKER["catalog"] = load_catalog(catalog_path)
    _WORKER["params"] = PipelineParams.from_dict(params_dict)


def _detection_quality(stars, truth: dict) -> dict:
    """Precision / recall / position error against all rendered sources (stars + fakes)."""
    true_xy = np.array(truth.get("true_xy", []), float).reshape(-1, 2)
    mags = np.array(truth.get("mags", []), float)
    det = np.array([[s.x, s.y] for s in stars], float).reshape(-1, 2)
    out = {"det_precision": "", "det_recall": "", "det_recall_bright": "", "det_pos_err_px": ""}
    if len(true_xy) == 0 or len(det) == 0:
        return out
    d_det, _ = cKDTree(true_xy).query(det)
    d_true, _ = cKDTree(det).query(true_xy)
    hit = d_true < DET_MATCH_PX
    out["det_precision"] = float(np.mean(d_det < DET_MATCH_PX))
    out["det_recall"] = float(np.mean(hit))
    if len(mags) == len(true_xy) and np.any(mags <= BRIGHT_MAG):
        out["det_recall_bright"] = float(np.mean(hit[mags <= BRIGHT_MAG]))
    if hit.any():
        out["det_pos_err_px"] = float(np.mean(d_true[hit]))
    return out


def _evaluate_one(job: dict) -> dict:
    catalog, params = _WORKER["catalog"], _WORKER["params"]
    path = Path(job["path"])
    row = {c: "" for c in COLUMNS}
    row.update(image=path.name, set=job["set"], true_abbr=job["true_abbr"])
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        row.update(status="error", pred_abbr="", correct=False)
        return row
    t0 = time.perf_counter()
    det, m = run(img, catalog, params)
    runtime = (time.perf_counter() - t0) * 1e3
    true = None if job["true_abbr"] in ("", "none") else job["true_abbr"]
    pred = m.abbr
    row.update(
        pred_abbr=pred or "none", status=m.status, correct=(pred == true),
        in_top3=(true is None and m.status == "unknown") or (true in [c["abbr"] for c in m.candidates]),
        confidence=m.confidence, score=m.score, n_detected=m.n_detected, n_inliers=m.n_inliers,
        runtime_ms=runtime, candidates=";".join(f"{c['abbr']}:{c['score']:.3f}" for c in m.candidates),
        **{k: m.breakdown.get(k, "") for k in ("weighted_inliers", "residual", "brightness_corr", "votes")},
    )
    if job.get("truth"):
        truth = json.loads(Path(job["truth"]).read_text(encoding="utf-8"))
        rp = truth.get("render", {})
        row.update(rotation=truth.get("rotation_deg", ""), scale=truth.get("scale_px", ""),
                   offset_deg=truth.get("offset_deg", ""), noise_px=truth.get("noise_px", ""),
                   drop_frac=truth.get("drop_frac", ""), extra_frac=truth.get("extra_frac", ""),
                   drop_mode=truth.get("drop_mode", ""), psf_sigma=rp.get("psf_sigma", ""),
                   noise_sigma=rp.get("noise_sigma", ""), hot_pixels=rp.get("hot_pixels", ""),
                   trails=rp.get("trails", ""))
        row.update(_detection_quality(det.stars, truth))
    return row


def _ensure_synthetic(args) -> Path:
    p = args.synthetic_dir / "params.json"
    want = {"seed": args.seed, "n_per_class": args.n_per_class, "drop_mode": args.drop_mode}
    if p.exists():
        have = json.loads(p.read_text(encoding="utf-8"))
        if all(have.get(k) == v for k, v in want.items()) and (args.synthetic_dir / "labels.csv").exists():
            return args.synthetic_dir
    print(f"[gen ] synthetic set: seed={args.seed}, n_per_class={args.n_per_class}, "
          f"drop_mode={args.drop_mode} -> {args.synthetic_dir}")
    for f in args.synthetic_dir.glob("*"):
        if f.suffix in (".png", ".json", ".csv"):
            f.unlink()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import make_synthetic  # same scripts/ directory
    make_synthetic.main(["--n-per-class", str(args.n_per_class), "--seed", str(args.seed),
                         "--drop-mode", args.drop_mode,
                         "--out", str(args.synthetic_dir), "--catalog", str(args.catalog)])
    return args.synthetic_dir


def _jobs(set_name: str, args) -> list[dict]:
    if set_name == "synthetic":
        d = _ensure_synthetic(args)
        with open(d / "labels.csv", encoding="utf-8") as f:
            return [{"path": str(d / r["filename"]), "set": "synthetic", "true_abbr": r["true_abbr"],
                     "truth": str(d / r["truth"])} for r in csv.DictReader(f)]
    labels = REAL_DIR / "labels.csv"
    if not labels.exists():
        return []
    with open(labels, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("filename")]
    jobs = [{"path": str(REAL_DIR / r["filename"]), "set": "real", "true_abbr": r["true_abbr"].strip() or "none"}
            for r in rows]
    missing = [j["path"] for j in jobs if not Path(j["path"]).exists()]
    if missing:
        print(f"[warn] {len(missing)} real images listed but missing, skipped", file=sys.stderr)
    return [j for j in jobs if Path(j["path"]).exists()]


def summarize(rows: list[dict]) -> dict:
    pos = [r for r in rows if r["true_abbr"] not in ("", "none") and r["status"] != "error"]
    neg = [r for r in rows if r["true_abbr"] in ("", "none") and r["status"] != "error"]
    out = {"n_images": len(rows), "n_positive": len(pos), "n_empty": len(neg)}
    if pos:
        out["top1"] = float(np.mean([r["correct"] for r in pos]))
        out["top3"] = float(np.mean([r["in_top3"] for r in pos]))
        out["wrong_confident"] = int(sum(r["status"] == "ok" and not r["correct"] for r in pos))
        out["per_class_top1"] = {a: float(np.mean([r["correct"] for r in pos if r["true_abbr"] == a]))
                                 for a in sorted({r["true_abbr"] for r in pos})}
    if neg:
        out["empty_unknown_rate"] = float(np.mean([r["status"] == "unknown" for r in neg]))
        out["empty_false_positives"] = {}
        for r in neg:
            if r["status"] == "ok":
                out["empty_false_positives"][r["pred_abbr"]] = out["empty_false_positives"].get(r["pred_abbr"], 0) + 1
    rt = [r["runtime_ms"] for r in rows if r["runtime_ms"] != ""]
    if rt:
        out["mean_runtime_ms"] = float(np.mean(rt))
    for k in ("det_recall_bright", "det_pos_err_px", "det_precision"):
        v = [r[k] for r in rows if r.get(k) not in ("", None)]
        if v:
            out[f"mean_{k}"] = float(np.mean(v))
    return out


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=("synthetic", "real", "all"), default="synthetic")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n-per-class", type=int, default=10)
    ap.add_argument("--drop-mode", choices=("random", "faintest", "maglimit"), default="maglimit",
                    help="scenario of the synthetic set (§13.8)")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    ap.add_argument("--params", type=Path, default=None, help="PipelineParams JSON (partial dicts allowed)")
    ap.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG_PATH)
    ap.add_argument("--synthetic-dir", type=Path, default=SYN_DIR)
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="1 = no process pool")
    args = ap.parse_args(argv)

    params = (PipelineParams.from_dict(json.loads(args.params.read_text(encoding="utf-8")))
              if args.params else PipelineParams())
    sets = ["synthetic", "real"] if args.set == "all" else [args.set]
    args.out.mkdir(parents=True, exist_ok=True)

    for set_name in sets:
        jobs = _jobs(set_name, args)
        if not jobs:
            print(f"[skip] {set_name}: no images")
            continue
        t0 = time.perf_counter()
        if args.workers <= 1:
            _init_worker(str(args.catalog), params.to_dict())
            rows = [_evaluate_one(j) for j in jobs]
        else:
            with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker,
                                     initargs=(str(args.catalog), params.to_dict())) as ex:
                rows = list(ex.map(_evaluate_one, jobs, chunksize=4))
        csv_path = args.out / f"eval_{set_name}.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=COLUMNS)
            wr.writeheader()
            wr.writerows(rows)
        summary = summarize(rows)
        meta = {
            "set": set_name, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "git_commit": _git_commit(), "seed": args.seed, "n_per_class": args.n_per_class,
            "catalog": str(args.catalog.relative_to(ROOT) if args.catalog.is_relative_to(ROOT) else args.catalog),
            "pipeline_params": params.to_dict(), "summary": summary,
        }
        if set_name == "synthetic":
            gp = args.synthetic_dir / "params.json"
            meta["generation_params"] = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else None
        (args.out / f"eval_{set_name}_params.json").write_text(
            json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

        print(f"\n== {set_name}: {len(rows)} images in {time.perf_counter() - t0:.1f} s -> {csv_path}")
        if "top1" in summary:
            print(f"top-1 {summary['top1']:.3f}   top-3 {summary['top3']:.3f}   "
                  f"wrong-but-confident {summary['wrong_confident']}/{summary['n_positive']}")
            print("per class: " + ", ".join(f"{k} {v:.2f}" for k, v in summary["per_class_top1"].items()))
        if "empty_unknown_rate" in summary:
            print(f"empty fields -> unknown: {summary['empty_unknown_rate']:.3f}   "
                  f"false positives: {summary['empty_false_positives']}")
        if "mean_det_recall_bright" in summary:
            print(f"detection: bright recall {summary['mean_det_recall_bright']:.3f}, "
                  f"position error {summary.get('mean_det_pos_err_px', float('nan')):.3f} px, "
                  f"precision {summary.get('mean_det_precision', float('nan')):.3f}")
        print(f"mean runtime {summary.get('mean_runtime_ms', float('nan')):.0f} ms / image")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
