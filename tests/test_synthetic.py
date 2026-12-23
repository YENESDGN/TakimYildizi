"""Synthetic point-set generator (docs/IDE_PROMPT.md §6)."""

import numpy as np
import pytest

from core.catalog import load_catalog
from core.matching import apply_transform
from core.synthetic import make_point_set, make_random_point_set


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


def test_truth_is_consistent(catalog):
    con = catalog["UMa"]
    stars, t = make_point_set(con, np.random.default_rng(0), noise_px=0.0)
    m = len(con.match_idx)
    assert t["n_dropped"] == round(0.2 * m) and t["n_fake"] == round(0.3 * m)
    assert len(stars) == t["n_real"] + t["n_fake"] == len(t["star_template_idx"])
    A = np.array(t["transform"])
    proj = con.project(t["tangent_ra_deg"], t["tangent_dec_deg"])
    for s, ti, txy in zip(stars, t["star_template_idx"], t["true_xy"]):
        assert (s.x, s.y) == pytest.approx(tuple(txy))  # noise 0
        if ti >= 0:
            assert apply_transform(A, proj[ti][None])[0] == pytest.approx([s.x, s.y], abs=1e-6)
    fluxes = [s.flux for s in stars]
    assert fluxes == sorted(fluxes, reverse=True)


def test_deterministic_and_in_frame(catalog):
    a, ta = make_point_set(catalog["Leo"], np.random.default_rng(7))
    b, tb = make_point_set(catalog["Leo"], np.random.default_rng(7))
    assert a == b and ta == tb
    w, h = ta["image_size"]
    assert all(0 <= s.x <= w - 1 and 0 <= s.y <= h - 1 for s in a)
    assert ta["n_outside"] == 0  # random scale is capped so the template fits


def test_explicit_parameters_respected(catalog):
    _, t = make_point_set(catalog["Ori"], np.random.default_rng(1), rotation_deg=30.0,
                          scale_px=400.0, offset_deg=12.0)
    assert t["rotation_deg"] == 30.0 and t["scale_px"] == 400.0
    assert t["offset_deg"] == pytest.approx(12.0, abs=1e-6)


def test_random_point_set():
    stars, t = make_random_point_set(np.random.default_rng(0), n_stars=15)
    assert len(stars) == 15 and t["abbr"] is None and set(t["star_template_idx"]) == {-1}


def test_drop_mode_faintest(catalog):
    con = catalog["UMa"]
    _, t = make_point_set(con, np.random.default_rng(5), drop_mode="faintest", extra_frac=0.0, drop_frac=0.3)
    kept = {i for i in t["star_template_idx"] if i >= 0}
    dropped = set(con.match_idx.tolist()) - kept
    assert len(dropped) == round(0.3 * len(con.match_idx))
    assert max(con.mags[list(kept)]) <= min(con.mags[list(dropped)])
    with pytest.raises(ValueError):
        make_point_set(con, np.random.default_rng(5), drop_mode="bogus")


def test_drop_mode_maglimit(catalog):
    con = catalog["Ori"]
    _, t = make_point_set(con, np.random.default_rng(6), drop_mode="maglimit", mag_limit_range=(2.0, 3.0),
                          extra_frac=0.0)
    kept = [i for i in t["star_template_idx"] if i >= 0]
    expected = [i for i in con.match_idx if con.mags[i] <= t["mag_limit"]]
    assert 2.0 <= t["mag_limit"] <= 3.0 and sorted(kept) == sorted(expected)
    assert t["n_dropped"] == len(con.match_idx) - len(expected) > 0
    # with the default range Cassiopeia never loses a star (faintest: m = 3.38), unlike with "random"
    for seed in range(10):
        _, t = make_point_set(catalog["Cas"], np.random.default_rng(seed), drop_mode="maglimit", extra_frac=0.0)
        assert t["n_dropped"] == 0
    assert make_point_set(con, np.random.default_rng(6))[1]["mag_limit"] is None
