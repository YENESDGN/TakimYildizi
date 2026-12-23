"""Pipeline, rendering and evaluate.py (docs/IDE_PROMPT.md §4, §5.5, §8; Phase 4)."""

import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from core.catalog import load_catalog
from core.config import PipelineParams, RenderParams
from core.matching import apply_transform
from core.pipeline import run
from core.render import ascii_fold, project_lines, project_template, render_result
from core.synthetic import make_point_set, make_random_point_set, render_star_field

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


@pytest.fixture(scope="module")
def orion(catalog):
    rng = np.random.default_rng(11)
    stars, truth = make_point_set(catalog["Ori"], rng, noise_px=0.0)
    img = render_star_field(stars, tuple(truth["image_size"]), rng, hot_pixels=0)
    return img, truth


@pytest.fixture(scope="module")
def ev():
    """scripts/evaluate.py as a module (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("evaluate", ROOT / "scripts" / "evaluate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pipeline_end_to_end(catalog, orion):
    img, truth = orion
    det, m = run(img, catalog, PipelineParams(), debug=True)
    assert m.status == "ok" and m.abbr == "Ori"
    assert det.debug is not None and {"detection", "pipeline_total"} <= set(m.timing_ms)
    # projected template lands on the true star positions (original px)
    pts = project_template(m, catalog)
    true = {ti: xy for ti, xy in zip(truth["star_template_idx"], truth["true_xy"]) if ti >= 0}
    err = [np.hypot(*(pts[ti] - np.array(xy))) for ti, xy in true.items()]
    assert np.median(err) < 1.0


def test_render_draws_lines_and_label(catalog, orion):
    img, _ = orion
    _, m = run(img, catalog, PipelineParams())
    out = render_result(img, m, catalog, RenderParams())
    assert out.shape == img.shape and out.dtype == np.uint8 and not np.array_equal(out, img)
    lines = project_lines(m, catalog)
    assert len(lines) == len(catalog["Ori"].lines) and all(len(l) == 4 for l in lines)
    # a pixel on the first line carries the line colour (BGR)
    x1, y1, x2, y2 = lines[0]
    mx, my = int(round((x1 + x2) / 2)), int(round((y1 + y2) / 2))
    patch = out[my - 1:my + 2, mx - 1:mx + 2].reshape(-1, 3)
    assert np.any(np.all(np.abs(patch.astype(int) - RenderParams().line_color) < 60, axis=1))


def test_render_unknown_leaves_scene_and_labels(catalog):
    rng = np.random.default_rng(1)
    stars, t = make_random_point_set(rng)
    img = render_star_field(stars, tuple(t["image_size"]), rng)
    _, m = run(img, catalog, PipelineParams())
    if m.status == "ok":
        pytest.skip("random field recognised; covered by evaluation statistics")
    out = render_result(img, m, catalog, RenderParams())
    assert project_lines(m, catalog) == [] and out.shape == img.shape


def test_ascii_fold():
    assert ascii_fold("Büyükayı Kraliçe Kuğu İkizler Boğa Çoban") == "Buyukayi Kralice Kugu Ikizler Boga Coban"


def test_evaluate_script_writes_csv_and_params(ev, tmp_path):
    syn, out = tmp_path / "syn", tmp_path / "results"
    assert ev.main(["--set", "synthetic", "--seed", "3", "--n-per-class", "1", "--synthetic-dir", str(syn),
                    "--out", str(out), "--workers", "1"]) == 0
    with open(out / "eval_synthetic.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 10 + 2
    assert set(ev.COLUMNS) == set(rows[0])
    meta = json.loads((out / "eval_synthetic_params.json").read_text(encoding="utf-8"))
    assert meta["seed"] == 3 and "pipeline_params" in meta and "top1" in meta["summary"]
    assert PipelineParams.from_dict(meta["pipeline_params"]) == PipelineParams()


def test_evaluate_regenerates_set_from_another_scenario(ev, tmp_path):
    """A cached synthetic set is only reused when it was drawn with the same scenario (§13.8)."""
    syn = tmp_path / "syn"
    base = ["--set", "synthetic", "--seed", "4", "--n-per-class", "1", "--synthetic-dir", str(syn),
            "--out", str(tmp_path / "out"), "--workers", "1"]
    mode = lambda: json.loads((syn / "params.json").read_text(encoding="utf-8"))["drop_mode"]
    assert ev.main(base + ["--drop-mode", "random"]) == 0 and mode() == "random"
    stamp = (syn / "Ori_000.png").stat().st_mtime_ns
    assert ev.main(base + ["--drop-mode", "random"]) == 0 and (syn / "Ori_000.png").stat().st_mtime_ns == stamp
    assert ev.main(base) == 0 and mode() == "maglimit"


def test_real_photos(ev, tmp_path):
    """Licensed real photos (data/samples/real): portraits are recognised, skies outside the catalogue
    are rejected and no photo gets a wrong name. Wide landscape shots may stay 'unknown' (HANDOFF §7)."""
    assert ev.main(["--set", "real", "--out", str(tmp_path), "--workers", "1"]) == 0
    with open(tmp_path / "eval_real.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    group = lambda name: [r for r in rows if r["image"].startswith(name + "_")]
    assert (len(group("portrait")), len(group("none")), len(group("wide"))) == (10, 13, 12)
    assert all(r["correct"] == "True" for r in group("portrait") + group("none"))
    assert all(r["pred_abbr"] in (r["true_abbr"], "none") for r in rows)
